"""Synthetic beneficiary data for the prototype.

Simulates ~500 real people moving through School Adoption -> Skill Development ->
Impact Hiring, then writes each program's rows into its own messy spreadsheet with
its own headers, formats and data-entry errors. The truth (which row is which
person) goes into a separate answer key that only evaluate.py reads.

    uv run python -m pathways.synth --people 500 --seed 42
"""
from __future__ import annotations

import argparse
import datetime as dt
import random
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from pathways.config import settings

D = dt.date

FEMALE = [
    "Priya", "Lakshmi", "Sravani", "Swathi", "Divya", "Anusha", "Keerthi", "Mounika",
    "Bhavani", "Sirisha", "Haritha", "Navya", "Pavani", "Ramya", "Sneha", "Kavya",
    "Deepika", "Sowmya", "Manasa", "Harika", "Spandana", "Akhila", "Vaishnavi",
    "Tejaswini", "Sahithi", "Varsha", "Ayesha", "Fatima", "Sana", "Shabana",
]
MALE = [
    "Srinivas", "Ravi", "Suresh", "Mahesh", "Ramesh", "Venkatesh", "Naresh", "Rajesh",
    "Praveen", "Kiran", "Vamshi", "Saikumar", "Anil", "Sandeep", "Arjun", "Nikhil",
    "Harish", "Charan", "Teja", "Akhil", "Rakesh", "Shiva", "Prashanth", "Ganesh",
    "Bharath", "Yashwanth", "Vinay", "Irfan", "Imran", "Rahman",
]
MUSLIM_GIVEN = {"Ayesha", "Fatima", "Sana", "Shabana", "Irfan", "Imran", "Rahman"}
SURNAMES = [
    "Reddy", "Rao", "Goud", "Yadav", "Naidu", "Kothapalli", "Bandi", "Gundu", "Pittala",
    "Chinthala", "Mekala", "Boddu", "Kurra", "Erla", "Thota", "Gajula", "Madiraju",
    "Pasham", "Banoth", "Bhukya", "Nayak", "Chary", "Varma", "Sharma",
]
MUSLIM_SURNAMES = ["Shaik", "Syed", "Khan", "Mohammed"]
GUARDIANS = [
    "Srinivas", "Ramesh", "Venkatesh", "Narsimha", "Yadagiri", "Mallesh", "Raju",
    "Anjaiah", "Balaraju", "Krishna", "Sathaiah", "Ramulu", "Chandraiah", "Shankar",
    "Lingaiah", "Pochaiah", "Ramchander", "Komuraiah", "Ilaiah", "Sailu",
]
MUSLIM_GUARDIANS = ["Yousuf", "Ismail", "Khaja", "Hussain", "Ahmed", "Rasheed"]

# Real-world spelling variants seen across hand-typed sheets.
VARIANTS = {
    "Srinivas": ["Shrinivas", "Sreenivas", "Srinivasa"], "Lakshmi": ["Laxmi", "Lakshmy"],
    "Sravani": ["Shravani"], "Swathi": ["Swati"], "Divya": ["Dhivya"], "Kavya": ["Kaavya"],
    "Priya": ["Priyaa", "Preeya"], "Saikumar": ["Sai Kumar", "Sai"],
    "Vamshi": ["Vamsi", "Vamsee"], "Prashanth": ["Prasanth", "Prashant"],
    "Bharath": ["Bharat"], "Yashwanth": ["Yashwant"], "Haritha": ["Harita"],
    "Sowmya": ["Soumya", "Saumya"], "Keerthi": ["Kirthi", "Keerti"],
    "Mounika": ["Mownika"], "Spandana": ["Spandhana"], "Akhila": ["Akila"],
    "Tejaswini": ["Tejasvini"], "Harish": ["Hareesh"], "Nikhil": ["Nikil"],
    "Anil": ["Aneel"], "Venkatesh": ["Venkatesha", "Venkatesam"], "Ramya": ["Ramyaa"],
    "Shaik": ["Shaikh", "Sheikh", "Sk"], "Mohammed": ["Mohd", "Md", "Muhammad"],
    "Goud": ["Gowd", "Goude"], "Naidu": ["Naydu"], "Yadav": ["Yadhav"],
    "Reddy": ["Redy", "Reddi"], "Chary": ["Chari", "Achary"], "Banoth": ["Banot"],
    "Ayesha": ["Aisha", "Ayisha"], "Fatima": ["Fathima"], "Rahman": ["Rehman"],
    "Irfan": ["Irfaan"], "Narsimha": ["Narasimha", "Narsimlu"], "Ramulu": ["Ramlu"],
}

AREAS = {
    "HYD": ["Nampally", "Malakpet", "Mehdipatnam", "Golconda", "Amberpet"],
    "RRD": ["Gandipet", "Shamshabad", "Rajendranagar", "Moinabad", "Chevella"],
    "MDL": ["Bachupally", "Medchal", "Kukatpally", "Nizampet", "Quthbullapur"],
    "SRD": ["Patancheru", "Sangareddy", "Zaheerabad", "Ameenpur"],
    "WGL": ["Kazipet", "Hanamkonda", "Narsampet", "Wardhannapet"],
    "NLG": ["Miryalaguda", "Nalgonda", "Devarakonda"],
    "KMM": ["Khammam", "Kothagudem", "Sathupally"],
    "KNR": ["Huzurabad", "Karimnagar", "Jammikunta"],
    "MBN": ["Jadcherla", "Mahabubnagar", "Devarkadra"],
    "NZB": ["Armoor", "Nizamabad", "Bodhan"],
}
PIN_PREFIX = {"HYD": "5000", "RRD": "5012", "MDL": "5000", "SRD": "5023", "WGL": "5060",
              "NLG": "5082", "KMM": "5070", "KNR": "5051", "MBN": "5090", "NZB": "5032"}
DISTRICT_WEIGHTS = {"HYD": 18, "RRD": 16, "MDL": 20, "SRD": 10, "WGL": 10,
                    "NLG": 6, "KMM": 5, "KNR": 5, "MBN": 5, "NZB": 5}

COURSES = {
    "Customer Relationship Management": "Customer Care Executive",
    "IT-ITES Data Entry Operator": "Data Entry Operator",
    "Retail Sales Associate": "Retail Sales Associate",
    "Electrician Assistant": "Assistant Electrician",
    "Beauty & Wellness": "Beauty Therapist",
    "Tally & Accounting": "Accounts Assistant",
    "Field Technician - AC": "AC Technician",
    "Hospitality - F&B Service": "F&B Steward",
}
CENTRES = {
    "Kukatpally": ["MDL", "HYD", "SRD"], "Ameerpet": ["HYD", "RRD"],
    "Shamshabad": ["RRD", "MBN"], "Hanamkonda": ["WGL", "KNR", "KMM"],
    "Nalgonda": ["NLG", "KMM"], "Nizamabad": ["NZB", "KNR"],
}
ADDON_COURSES = ["Spoken English & Soft Skills", "Digital Literacy", "Work Readiness Bootcamp"]
EMPLOYERS = [
    "Deccan Retail Pvt Ltd", "Charminar BPO Services", "Hitech Facility Solutions",
    "Golconda Logistics", "Banjara Hospitality Group", "Kakatiya Electricals",
    "Musi Valley Pharma Distributors", "Pearl City Telecom Services",
    "Secunderabad Auto Care", "Nizam Foods Pvt Ltd", "Cyberabad Customer Care",
    "Lumbini Beauty Studios", "Godavari Accounting Services", "Telangana Cool Tech",
]


@dataclass
class Person:
    pid: str
    given: str
    surname: str
    gender: str
    dob: dt.date
    guardian: str
    parent_phone: str
    own_phone: str
    later_phone: str | None
    district: str
    area: str
    pincode: str
    aadhaar4: str
    consent: bool
    name_style: int = 0
    showcase: bool = False


@dataclass
class World:
    people: dict[str, Person] = field(default_factory=dict)
    school: list[dict] = field(default_factory=list)
    skilling: list[dict] = field(default_factory=list)
    hiring: list[dict] = field(default_factory=list)


class Generator:
    def __init__(self, n_people: int, seed: int, as_of: dt.date):
        self.n = n_people
        self.r = random.Random(seed)
        self.as_of = as_of
        self.w = World()
        self.schools = pd.read_csv(settings().masters_dir / "schools.csv")
        self.districts = pd.read_csv(settings().masters_dir / "districts.csv")
        self._phones: set[str] = set()
        self._pid = 0

    # ---------- basic draws ----------
    def phone(self) -> str:
        while True:
            p = self.r.choice("6789") + "".join(self.r.choice("0123456789") for _ in range(9))
            if p not in self._phones:
                self._phones.add(p)
                return p

    def date_between(self, a: dt.date, b: dt.date) -> dt.date:
        if b <= a:
            return a
        return a + dt.timedelta(days=self.r.randint(0, (b - a).days))

    def new_pid(self) -> str:
        self._pid += 1
        return f"P{self._pid:04d}"

    def make_person(self, gender=None, dob=None, district=None, family: Person | None = None,
                    given=None, surname=None) -> Person:
        r = self.r
        gender = gender or r.choice("FM")
        if family:
            muslim = family.surname in MUSLIM_SURNAMES
        else:
            muslim = r.random() < 0.12
        pool = FEMALE if gender == "F" else MALE
        pool = [g for g in pool if (g in MUSLIM_GIVEN) == muslim]
        if family:
            pool = [g for g in pool if g != family.given] or pool
        given = given or r.choice(pool)
        surname = surname or (family.surname if family else
                              r.choice(MUSLIM_SURNAMES if muslim else SURNAMES))
        district = district or (family.district if family else
                                r.choices(list(DISTRICT_WEIGHTS), list(DISTRICT_WEIGHTS.values()))[0])
        area = family.area if family else r.choice(AREAS[district])
        p = Person(
            pid=self.new_pid(), given=given, surname=surname, gender=gender,
            dob=dob or D(2004, 1, 1), guardian=family.guardian if family else
            r.choice(MUSLIM_GUARDIANS if muslim else GUARDIANS),
            parent_phone=family.parent_phone if family else self.phone(),
            own_phone=self.phone(), later_phone=self.phone() if r.random() < 0.3 else None,
            district=district, area=area,
            pincode=family.pincode if family else PIN_PREFIX[district] + f"{r.randint(1, 99):02d}",
            aadhaar4=f"{r.randint(0, 9999):04d}",
            consent=family.consent if family else r.random() > 0.03,
            name_style=r.randint(0, 3),
        )
        self.w.people[p.pid] = p
        return p

    # ---------- journeys ----------
    def simulate(self):
        r = self.r
        self.plant_showcase()
        while len(self.w.people) < self.n:
            roll = r.random()
            if roll < 0.56:
                p = self.make_person()
                self.school_path(p)
                # ~12% of school students have a sibling in an adopted school too:
                # same surname, guardian, home phone and village (hard negatives).
                if r.random() < 0.12 and len(self.w.people) < self.n:
                    sib = self.make_person(family=p)
                    self.school_path(sib, sibling_of=p)
            elif roll < 0.88:
                p = self.make_person()
                start = self.date_between(D(2022, 1, 1), self.as_of - dt.timedelta(days=20))
                age = r.randint(18, 27)
                p.dob = self.dob_for_age(age, start)
                self.skilling_path(p, start, via="direct")
            else:
                p = self.make_person()
                join = self.date_between(D(2022, 1, 1), self.as_of - dt.timedelta(days=5))
                p.dob = self.dob_for_age(r.randint(20, 30), join)
                self.hiring_path(p, join, course=None)

    def dob_for_age(self, age: int, on: dt.date) -> dt.date:
        y = on.year - age
        return D(y, 1, 1) + dt.timedelta(days=self.r.randint(0, 364))

    def school_path(self, p: Person, sibling_of: Person | None = None,
                    forced: dict | None = None):
        r = self.r
        cur_ay = self.as_of.year if self.as_of.month >= 6 else self.as_of.year - 1
        sch = self.schools[self.schools.district_id == p.district]
        if sibling_of is not None:
            school = self.w.school[-1]["_school_id"]
            school = self.schools[self.schools.school_id == school].iloc[0]
        elif forced:
            school = self.schools[self.schools.school_id == forced["school"]].iloc[0]
        else:
            school = (sch if len(sch) else self.schools).sample(1, random_state=r.randint(0, 10**6)).iloc[0]
        max_class = int(school.max_class)
        if forced:
            c, y = forced["class"], forced["ay"]
        else:
            c = r.choice([6, 7, 8, 8, 9, 9, 10, 11] if max_class == 12 else [6, 7, 8, 8, 9, 9, 10])
            y = r.randint(2019, cur_ay)
            if sibling_of is not None:
                c = max(6, min(max_class, c))
        if p.dob == D(2004, 1, 1):
            p.dob = D(y - c - 5 - r.choice([0, 0, 1]), r.randint(1, 12), r.randint(1, 28))
        adm = f"{school.school_id}/{y % 100:02d}/{r.randint(100, 999)}"
        exit_info = None
        while y <= cur_ay:
            row = dict(_pid=p.pid, _school_id=school.school_id, cls=c, ay=y, adm=adm)
            if y == cur_ay:
                row["status"] = "Continuing"
                self.w.school.append(row)
                break
            drop_p = 0.0 if forced else (0.05 if c < 10 else 0.08)
            if r.random() < drop_p:
                row["status"] = "Dropped out"
                self.w.school.append(row)
                exit_info = ("dropped", c, D(y + 1, r.choice([1, 2, 3]), 15))
                break
            if c in (10, 12):
                row["status"] = "Passed"
                self.w.school.append(row)
                if c == 10 and max_class == 12 and (forced or r.random() < 0.65):
                    c, y = 11, y + 1
                    continue
                exit_info = (f"passed{c}", c, D(y + 1, 4, 30))
                break
            row["status"] = "Promoted"
            self.w.school.append(row)
            c, y = c + 1, y + 1
        if not exit_info or forced:
            return
        kind, cls, exit_date = exit_info
        if exit_date >= self.as_of:
            return
        p_skill = {"passed12": 0.55, "passed10": 0.38, "dropped": 0.30}[kind]
        if r.random() < p_skill:
            gap = r.choice([30, 45, 60, 75, 90, 120, 150, 200, 300])
            start = exit_date + dt.timedelta(days=gap)
            age = (start - p.dob).days // 365
            if start < self.as_of - dt.timedelta(days=10) and age >= 15:
                self.skilling_path(p, start, via="school")

    def skilling_path(self, p: Person, start: dt.date, via: str, forced: dict | None = None):
        r = self.r
        course = forced["course"] if forced else r.choice(list(COURSES))
        centres = [c for c, ds in CENTRES.items() if p.district in ds] or list(CENTRES)
        centre = forced["centre"] if forced else r.choice(centres)
        end = start + dt.timedelta(days=90)
        row = dict(_pid=p.pid, course=course, centre=centre, start=start, end=end, via=via)
        if end > self.as_of:
            row.update(status="Ongoing", assessment="")
            self.w.skilling.append(row)
            return
        if forced or r.random() < 0.80:
            passed = forced or r.random() < 0.85
            row.update(status="Completed", assessment="Pass" if passed else "Fail")
        else:
            row.update(status="Dropped", assessment="", end=start + dt.timedelta(days=r.randint(10, 60)))
        self.w.skilling.append(row)
        # occasional duplicate data entry of the same enrolment
        if r.random() < 0.03 and not forced:
            self.w.skilling.append(dict(row, _dup=True))
        if forced:
            self.hiring_path(p, forced["join"], course=course, forced=forced)
            return
        if row["status"] == "Completed" and r.random() < 0.35 and via != "add-on":
            # many learners take a short add-on course right after the main one
            a_start = row["end"] + dt.timedelta(days=r.randint(3, 25))
            a_end = a_start + dt.timedelta(days=30)
            if a_end < self.as_of:
                self.w.skilling.append(dict(_pid=p.pid, course=r.choice(ADDON_COURSES), centre=centre,
                                            start=a_start, end=a_end, via="add-on",
                                            status="Completed", assessment="Pass" if r.random() < 0.9 else ""))
        if row["status"] == "Dropped" and r.random() < 0.25:
            restart = row["end"] + dt.timedelta(days=r.randint(60, 200))
            if restart < self.as_of - dt.timedelta(days=10):
                self.skilling_path(p, restart, via="re-enrol")
            return
        if row["assessment"] == "Pass" and r.random() < 0.68:
            gap = r.randint(5, 30) if r.random() < 0.7 else r.randint(31, 120)
            join = end + dt.timedelta(days=gap)
            if join < self.as_of:
                self.hiring_path(p, join, course=course)

    def hiring_path(self, p: Person, join: dt.date, course: str | None, forced: dict | None = None):
        r = self.r
        role = COURSES[course] if course else r.choice(list(COURSES.values()))
        row = dict(_pid=p.pid, employer=forced["employer"] if forced else r.choice(EMPLOYERS),
                   role=role, join=join, course=course,
                   salary=r.choice(range(9000, 19001, 500)))
        due3, due6 = join + dt.timedelta(days=90), join + dt.timedelta(days=180)
        if due3 <= self.as_of and (forced or r.random() < 0.80):
            row["fu3"] = due3 + dt.timedelta(days=r.randint(0, 12))
            row["fu3_status"] = "Working" if (forced or r.random() < 0.80) else r.choice(["Left", "Not reachable"])
            if row["fu3_status"] == "Working" and due6 <= self.as_of and (forced or r.random() < 0.72):
                row["fu6"] = due6 + dt.timedelta(days=r.randint(0, 15))
                row["fu6_status"] = "Working" if (forced or r.random() < 0.85) else "Left"
        self.w.hiring.append(row)
        # job changes show up as a fresh placement row
        left = row.get("fu3_status") in ("Left", "Not reachable") or row.get("fu6_status") == "Left"
        if not forced and (left and r.random() < 0.5 or r.random() < 0.12):
            nxt = join + dt.timedelta(days=r.randint(120, 320))
            if nxt < self.as_of:
                self.hiring_path(p, nxt, course=course)

    def plant_showcase(self):
        """Priya Kothapalli: adopted school -> skilling -> job -> retained."""
        p = self.make_person(gender="F", dob=D(2006, 3, 14), district="MDL",
                             given="Priya", surname="Kothapalli")
        p.guardian, p.area, p.consent, p.showcase = "Srinivas", "Bachupally", True, True
        p.later_phone = None
        self.school_path(p, forced=dict(school="SCH01", **{"class": 10}, ay=2021))
        self.skilling_path(p, D(2024, 7, 8), via="school", forced=dict(
            course="Customer Relationship Management", centre="Kukatpally",
            join=D(2024, 10, 28), employer="Cyberabad Customer Care"))
        # A few other Priyas so search has to discriminate.
        for district, surname in [("MDL", "Reddy"), ("HYD", "Kothapalli"), ("RRD", "Goud"), ("WGL", "Bandi")]:
            q = self.make_person(gender="F", district=district, given="Priya", surname=surname)
            if surname == "Kothapalli":
                self.school_path(q)
            else:
                start = self.date_between(D(2023, 1, 1), self.as_of - dt.timedelta(days=100))
                q.dob = self.dob_for_age(self.r.randint(18, 23), start)
                self.skilling_path(q, start, via="direct")


# ---------------------------------------------------------------- rendering
class Renderer:
    """Turns clean simulated facts into the messy rows each program actually keeps."""

    def __init__(self, gen: Generator):
        self.g, self.r = gen, gen.r
        self.districts = gen.districts.set_index("district_id")
        self.schools = gen.schools.set_index("school_id")

    def variant(self, word: str, p: float) -> str:
        if word in VARIANTS and self.r.random() < p:
            return self.r.choice(VARIANTS[word])
        return word

    def typo(self, word: str, p: float = 0.04) -> str:
        if len(word) < 5 or self.r.random() >= p:
            return word
        i = self.r.randint(1, len(word) - 2)
        op = self.r.choice(["drop", "swap", "double"])
        if op == "drop":
            return word[:i] + word[i + 1:]
        if op == "swap":
            return word[:i] + word[i + 1] + word[i] + word[i + 2:]
        return word[:i] + word[i] + word[i:]

    def given(self, p: Person, pv=0.25) -> str:
        return self.typo(self.variant(p.given, pv))

    def surname(self, p: Person, pv=0.10) -> str:
        return self.typo(self.variant(p.surname, pv), 0.03)

    def full_name(self, p: Person, style: int) -> str:
        g, s = self.given(p), self.surname(p)
        if style == 0:
            out = f"{s.upper()} {g.upper()}"
        elif style == 1:
            out = f"{g} {s}"
        elif style == 2:
            out = f"{s[0]}. {g}"
        else:
            out = f"{g} {s[0]}"
        if self.r.random() < 0.10:
            title = {"F": ["Kumari", "Ku.", "Ms."], "M": ["Mr.", "Master"]}[p.gender]
            out = f"{self.r.choice(title)} {out}"
        if self.r.random() < 0.05:
            out = out.lower()
        if self.r.random() < 0.05:
            out = "  " + out.replace(" ", "  ") + " "
        return out

    def phone(self, number: str | None) -> str:
        if not number or self.r.random() < 0.03:
            return ""
        fmt = self.r.choice(["plain", "plain", "+91 sp", "0", "dash", "+91"])
        return {"plain": number, "+91 sp": f"+91 {number[:5]} {number[5:]}",
                "0": f"0{number[:5]} {number[5:]}", "dash": f"{number[:5]}-{number[5:]}",
                "+91": f"+91{number}"}[fmt]

    def dob(self, d: dt.date, fmts: list[str]) -> str:
        r = self.r
        if r.random() < 0.05:
            try:
                d = d.replace(year=d.year + r.choice([-1, 1]))
            except ValueError:
                d = d.replace(year=d.year + 1, day=28)
        if r.random() < 0.03 and d.day <= 12:
            d = d.replace(day=d.month, month=d.day)
        return d.strftime(r.choice(fmts))

    def district(self, did: str) -> str:
        row = self.districts.loc[did]
        if self.r.random() < 0.4:
            return self.r.choice(row.aliases.split("|")).title()
        return row.district

    def school(self, sid: str) -> str:
        row = self.schools.loc[sid]
        if self.r.random() < 0.5:
            return self.r.choice(row.aliases.split("|")).upper()
        return row.school

    def guardian(self, p: Person, surname_style: bool) -> str:
        g = self.typo(self.variant(p.guardian, 0.25))
        if not surname_style:
            return g
        return self.r.choice([g, f"{p.surname[0]}. {g}", f"{p.surname} {g}", f"{g} {p.surname}"])

    def consent(self, p: Person) -> str:
        if not p.consent:
            return "N"
        return "" if self.r.random() < 0.02 else "Y"

    def age_on(self, p: Person, on: dt.date) -> int:
        return (on - p.dob).days // 365

    # ---- sheets ----
    def school_sheet(self) -> pd.DataFrame:
        rows = []
        styles: dict[str, int] = {}
        for f in self.g.w.school:
            p = self.g.w.people[f["_pid"]]
            if p.pid not in styles or self.r.random() < 0.2:
                styles[p.pid] = self.r.choice([0, 0, 0, 1, 1, 2, 3])
            if p.showcase:
                styles[p.pid] = 0
            name = self.full_name(p, styles[p.pid])
            if p.showcase:
                name = "KOTHAPALLI PRIYA"
            rows.append({
                "Adm No": f["adm"] if self.r.random() > 0.05 else "",
                "Academic Year": f"{f['ay']}-{(f['ay'] + 1) % 100:02d}",
                "School Name": self.school(f["_school_id"]),
                "Class": f["cls"] if self.r.random() > 0.3 else f"{['', '', '', '', '', '', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII'][f['cls']]}",
                "Student Name": name,
                "Gender": {"F": self.r.choice(["F", "Girl", "Female"]), "M": self.r.choice(["M", "Boy", "Male"])}[p.gender],
                "DOB": self.dob(p.dob, ["%d/%m/%Y", "%d/%m/%Y", "%d-%m-%Y"]) if self.r.random() > 0.08 else "",
                "Father's Name": self.guardian(p, surname_style=True),
                "Parent Mobile": self.phone(p.parent_phone),
                "Village/Area": p.area,
                "District": self.district(p.district),
                "Year-end Status": f["status"],
                "Consent for data sharing": self.consent(p),
                "_pid": p.pid,
            })
        return pd.DataFrame(rows)

    def skilling_sheet(self) -> pd.DataFrame:
        rows = []
        fmts = ["%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d %b %Y", "%d.%m.%Y"]
        for i, f in enumerate(self.g.w.skilling):
            p = self.g.w.people[f["_pid"]]
            age = self.age_on(p, f["start"])
            own = age >= 18 and self.r.random() < 0.75
            first, last = self.given(p), self.surname(p)
            lr = self.r.random()
            if lr < 0.15:
                last = last[0]
            elif lr < 0.20:
                last = ""
            elif lr < 0.28:
                first, last = last, first
            has_dob = self.r.random() < 0.65
            prev_school = ""
            if f["via"] == "school" and self.r.random() < 0.45:
                sid = next((s["_school_id"] for s in self.g.w.school if s["_pid"] == p.pid), None)
                prev_school = self.school(sid) if sid else ""
            fu = {}
            if p.showcase:
                first, last, own, has_dob = "Priyaa", "K", True, True
                prev_school = "TSMS BACHUPALLY"
            rows.append({
                "Enrolment No": f"NSK-{f['start'].year}-{1000 + i}",
                "First Name": first.title() if self.r.random() < 0.8 else first.upper(),
                "Last Name": last,
                "Gender": {"F": "Female", "M": "Male"}[p.gender] if self.r.random() > 0.05 else "",
                "Date of Birth": self.dob(p.dob, fmts) if has_dob else "",
                "Age": "" if has_dob and self.r.random() < 0.5 else age + self.r.choice([0, 0, 0, 1]),
                "Mobile": self.phone(p.own_phone if own else p.parent_phone),
                "Father/Guardian Name": self.guardian(p, surname_style=False) if self.r.random() < 0.8 else "",
                "Qualification": self._qual(p, f),
                "Previous School": prev_school,
                "Course": f["course"],
                "Centre": f"Nirmaan Skill Centre - {f['centre']}",
                "Batch Start": f["start"].strftime("%d-%m-%Y"),
                "Batch End": f["end"].strftime("%d-%m-%Y") if f["status"] != "Ongoing" else (f["start"] + dt.timedelta(days=90)).strftime("%d-%m-%Y"),
                "Status": f["status"],
                "Assessment": f["assessment"],
                "Aadhaar (last 4)": f"XXXX XXXX {p.aadhaar4}" if (self.r.random() < 0.5 or p.showcase) else "",
                "Village": p.area if self.r.random() < 0.7 else "",
                "District": self.district(p.district),
                "Pincode": p.pincode if self.r.random() < 0.8 else "",
                "Consent (Y/N)": self.consent(p),
                "_pid": p.pid, **fu,
            })
        return pd.DataFrame(rows)

    def _qual(self, p: Person, f: dict) -> str:
        sch = [s for s in self.g.w.school if s["_pid"] == p.pid]
        if sch:
            last = sch[-1]
            if last["status"] == "Dropped out":
                return f"{last['cls']}th (discontinued)"
            return "Inter pass" if last["cls"] == 12 else "SSC pass"
        return self.r.choice(["SSC pass", "Inter pass", "Inter pass", "Degree", "ITI"])

    def hiring_sheet(self) -> pd.DataFrame:
        rows = []
        for i, f in enumerate(self.g.w.hiring):
            p = self.g.w.people[f["_pid"]]
            style = self.r.choice([1, 1, 3, 3, 0, 4])
            name = self.given(p) if style == 4 else self.full_name(p, style)
            phone = p.later_phone or p.own_phone
            if p.showcase:
                name, phone = "Priya K.", p.own_phone
            rows.append({
                "Candidate Ref": f"IH{f['join'].strftime('%y%m')}-{i + 1:03d}",
                "Name of Employee": name,
                "Age": self.age_on(p, f["join"]) + self.r.choice([0, 0, 0, 1, -1]),
                "DOB": self.dob(p.dob, ["%d/%m/%Y", "%Y-%m-%d"]) if self.r.random() < 0.4 else "",
                "Contact Number": self.phone(phone),
                "Gender": p.gender if self.r.random() < 0.7 else "",
                "Employer": f["employer"],
                "Job Role": f["role"],
                "Date of Joining": f["join"].strftime("%d/%m/%Y"),
                "Monthly Salary (INR)": f["salary"],
                "Source / Training": f"Nirmaan - {f['course']}" if f["course"] else self.r.choice(["Walk-in", "Referral", "Job mela"]),
                "3M Follow-up Date": f["fu3"].strftime("%d/%m/%Y") if f.get("fu3") else "",
                "3M Status": f.get("fu3_status", ""),
                "6M Follow-up Date": f["fu6"].strftime("%d/%m/%Y") if f.get("fu6") else "",
                "6M Status": f.get("fu6_status", ""),
                "Work Location": self.district(p.district),
                "Pincode": p.pincode if self.r.random() < 0.6 else "",
                "Aadhaar Last 4": p.aadhaar4 if (self.r.random() < 0.6 or p.showcase) else "",
                "Consent": self.consent(p),
                "_pid": p.pid,
            })
        return pd.DataFrame(rows)


SHEETS = {"school_adoption": "school_sheet", "skilling": "skilling_sheet", "impact_hiring": "hiring_sheet"}


def generate(n_people: int = 500, seed: int = 42, out_dir: Path | None = None,
             answer_key: Path | None = None, as_of: dt.date | None = None) -> dict[str, pd.DataFrame]:
    s = settings()
    out_dir = Path(out_dir or s.raw_dir)
    answer_key = Path(answer_key or s.answer_key)
    out_dir.mkdir(parents=True, exist_ok=True)
    gen = Generator(n_people, seed, as_of or s.as_of)
    gen.simulate()
    rend = Renderer(gen)
    frames, key_rows = {}, []
    for program, method in SHEETS.items():
        df = getattr(rend, method)()
        # shuffle rows the way a sheet sorted by something unrelated would look
        df = df.sample(frac=1, random_state=seed).reset_index(drop=True)
        for i, pid in enumerate(df["_pid"]):
            key_rows.append({"program": program, "row_ref": f"R{i + 2}", "true_person_id": pid})
        public = df.drop(columns=["_pid"])
        public.to_excel(out_dir / s.programs[program]["file"], index=False, sheet_name="Beneficiaries")
        frames[program] = public
    pd.DataFrame(key_rows).to_csv(answer_key, index=False)
    return frames


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--people", type=int, default=500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out-dir", type=Path)
    ap.add_argument("--answer-key", type=Path)
    a = ap.parse_args()
    frames = generate(a.people, a.seed, a.out_dir, a.answer_key)
    total = sum(len(f) for f in frames.values())
    for prog, f in frames.items():
        print(f"{prog:16s} {len(f):5d} rows")
    key = pd.read_csv(a.answer_key or settings().answer_key)
    print(f"{'total':16s} {total:5d} rows  ->  {key.true_person_id.nunique()} real people")


if __name__ == "__main__":
    main()
