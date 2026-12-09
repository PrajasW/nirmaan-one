import { ApiError, GoogleGenAI, ThinkingLevel, type Content, type FunctionCall, type Part } from "@google/genai";
import { z } from "zod";
import { getCurrentUser } from "@/lib/session";
import { makeTools, TOOL_LABELS } from "@/lib/ai/tools";
import { can, ROLE_LABEL } from "@/lib/rbac";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/** Fast, stable default; override with GEMINI_MODEL in .env.local. */
const MODEL = process.env.GEMINI_MODEL || "gemini-3.5-flash-lite";
const MAX_TOOL_ROUNDS = 6;

const Body = z.object({
  messages: z
    .array(z.object({ role: z.enum(["user", "assistant"]), content: z.string().min(1).max(8000) }))
    .min(1)
    .max(40),
});

const SYSTEM = `You are Nirmaan One Assistant, the in-app helper of Nirmaan One — the lifecycle beneficiary tracking system of the Nirmaan Organization (an Indian NGO).
Nirmaan runs three programs in sequence: School Adoption Program (SAP, ages 10-17) → Skill Development Program (SDP, ages 18-29) → Impact Hiring (IHP, placements, ages 18-35). Every beneficiary has one Nirmaan ID (e.g. NO-2026-00012) that follows them across programs. "Eligible" means they completed a feeder program, meet the pathway rules and are not yet enrolled in the next one.

How to answer:
- Always use the tools to look up real data before answering a question about beneficiaries, programs, eligibility or outcomes. Never invent names, numbers or IDs; if the tools don't have it, say so.
- Be brief and scannable: lead with the answer, then a short list or a small markdown table. Use Indian number formatting and ₹ for money.
- Link every beneficiary or program you mention using the "url" from tool results, as a markdown link, e.g. [Priya Reddy](/beneficiaries/12). Copy the url value exactly, character for character; never build or guess links.
- You are read-only. If the user wants to change data (register, enroll, update progress, change roles), explain where to do it in the app, e.g. "Open their profile → Program enrollments", "Referrals page → Enroll selected".
- Respect privacy: if a tool says a field is hidden for the user's role, do not try to reveal it.
- Names can be partial; if a search returns several people, list them and ask which one.`;

type Event = { t: "text"; v: string } | { t: "tool"; name: string; label: string } | { t: "error"; v: string } | { t: "done" };

/** Never let the key leak into logs or responses. */
function redact(msg: string) {
  const key = process.env.GEMINI_API_KEY;
  return key ? msg.split(key).join("***") : msg;
}

function thinkingConfig(model: string) {
  // Gemini 2.x: budget 0 turns thinking off. Gemini 3.x+: thinking_budget is not supported — use a low level.
  return /^gemini-2\./.test(model) ? { thinkingBudget: 0 } : { thinkingLevel: ThinkingLevel.LOW };
}

export async function POST(req: Request) {
  const user = await getCurrentUser();
  if (!user) return new Response("Unauthorized", { status: 401 });

  const parsed = Body.safeParse(await req.json().catch(() => null));
  if (!parsed.success) return new Response("Bad request", { status: 400 });

  const history = parsed.data.messages.slice(-20);
  while (history.length && history[0].role !== "user") history.shift();

  const userContext = `Signed-in user: ${user.name} (${ROLE_LABEL[user.role]}). ${
    can(user, "pii:view")
      ? "This role may see personal contact details."
      : "This role must NOT see personal contact details (phone, email, date of birth, guardian)."
  } Today is ${new Date().toISOString().slice(0, 10)}.`;

  const tools = makeTools(user);
  const byName = new Map(tools.map((t) => [t.name, t]));
  const functionDeclarations = tools.map((t) => {
    const schema = z.toJSONSchema(t.inputSchema) as Record<string, unknown>;
    delete schema.$schema;
    return { name: t.name, description: t.description, parametersJsonSchema: schema };
  });

  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      const send = (e: Event) => controller.enqueue(encoder.encode(JSON.stringify(e) + "\n"));
      try {
        if (!process.env.GEMINI_API_KEY) {
          send({ t: "error", v: "The AI assistant isn't configured yet. Add GEMINI_API_KEY to .env.local and restart the server." });
          return;
        }
        const ai = new GoogleGenAI({ apiKey: process.env.GEMINI_API_KEY });
        const contents: Content[] = history.map((m) => ({ role: m.role === "assistant" ? "model" : "user", parts: [{ text: m.content }] }));

        for (let round = 0; round <= MAX_TOOL_ROUNDS; round++) {
          const response = await ai.models.generateContentStream({
            model: MODEL,
            contents,
            config: {
              systemInstruction: `${SYSTEM}\n\n${userContext}`,
              tools: [{ functionDeclarations }],
              thinkingConfig: thinkingConfig(MODEL),
              abortSignal: req.signal,
            },
          });

          // Keep the model's parts exactly as returned (incl. any thought signatures) for the next round.
          const modelParts: Part[] = [];
          const calls: FunctionCall[] = [];
          for await (const chunk of response) {
            for (const part of chunk.candidates?.[0]?.content?.parts ?? []) {
              modelParts.push(part);
              if (part.functionCall) {
                calls.push(part.functionCall);
                const name = part.functionCall.name ?? "";
                send({ t: "tool", name, label: TOOL_LABELS[name] ?? name });
              } else if (part.text && !part.thought) {
                send({ t: "text", v: part.text });
              }
            }
          }
          contents.push({ role: "model", parts: modelParts });
          if (!calls.length) break;
          if (round === MAX_TOOL_ROUNDS) {
            send({ t: "text", v: "\n\nI couldn't finish looking that up — please try a more specific question." });
            break;
          }

          // Run every requested tool (in parallel) and answer all calls in one turn.
          const results: Part[] = await Promise.all(
            calls.map(async (c): Promise<Part> => {
              const tool = c.name ? byName.get(c.name) : undefined;
              let result: unknown;
              if (!tool) result = { error: `Unknown tool ${c.name}` };
              else {
                const input = tool.inputSchema.safeParse(c.args ?? {});
                if (!input.success) result = { error: "Invalid arguments", issues: input.error.issues.map((i) => i.message) };
                else {
                  try {
                    result = JSON.parse(await tool.run(input.data as never));
                  } catch (e) {
                    result = { error: `Tool failed: ${(e as Error).message}` };
                  }
                }
              }
              return { functionResponse: { id: c.id, name: c.name, response: { result } } };
            }),
          );
          contents.push({ role: "user", parts: results });
        }
      } catch (err) {
        if (req.signal.aborted) return;
        console.error("[assistant]", redact(String((err as Error)?.stack ?? err)));
        let msg = "The assistant hit an error. Please try again.";
        if (err instanceof ApiError) {
          if (err.status === 400 && /api key/i.test(err.message)) msg = "The Gemini API key was rejected. Check GEMINI_API_KEY in .env.local.";
          else if (err.status === 401 || err.status === 403) msg = "The Gemini API key was rejected or lacks access. Check GEMINI_API_KEY in .env.local.";
          else if (err.status === 404) msg = `The model "${MODEL}" isn't available for this key. Set GEMINI_MODEL in .env.local.`;
          else if (err.status === 429) msg = "The assistant is busy (rate limit reached). Please wait a moment and try again.";
          else if (err.status >= 500) msg = "Gemini is temporarily unavailable. Please try again shortly.";
        }
        send({ t: "error", v: msg });
      } finally {
        send({ t: "done" });
        controller.close();
      }
    },
  });

  return new Response(stream, {
    headers: { "Content-Type": "application/x-ndjson; charset=utf-8", "Cache-Control": "no-store", "X-Accel-Buffering": "no" },
  });
}
