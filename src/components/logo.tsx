import Image from "next/image";

export function Logo({ light = false, stacked = false }: { light?: boolean; stacked?: boolean }) {
  return (
    <div className={stacked ? "flex flex-col items-start gap-1" : "flex items-center gap-2.5"}>
      <span className={`grid place-items-center ${light ? "rounded-xl bg-white p-1" : ""}`}>
        <Image src="/images/logo-mark.png" alt="" width={stacked ? 62 : 36} height={stacked ? 57 : 33} priority />
      </span>
      <div className={`font-bold leading-[1.05] tracking-tight ${stacked ? "text-[26px]" : "text-[17px]"} ${light ? "text-white" : "text-brand-800"}`}>
        Nirmaan{stacked ? <br /> : " "}One
      </div>
    </div>
  );
}
