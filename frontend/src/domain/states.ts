import type { Office, RaceSummary } from "../api/client";

/** FEC state codes: the 50 states, DC, the delegate territories, and `US` for President. */
export const STATE_NAMES: Record<string, string> = {
  AL: "Alabama",
  AK: "Alaska",
  AZ: "Arizona",
  AR: "Arkansas",
  CA: "California",
  CO: "Colorado",
  CT: "Connecticut",
  DE: "Delaware",
  FL: "Florida",
  GA: "Georgia",
  HI: "Hawaii",
  ID: "Idaho",
  IL: "Illinois",
  IN: "Indiana",
  IA: "Iowa",
  KS: "Kansas",
  KY: "Kentucky",
  LA: "Louisiana",
  ME: "Maine",
  MD: "Maryland",
  MA: "Massachusetts",
  MI: "Michigan",
  MN: "Minnesota",
  MS: "Mississippi",
  MO: "Missouri",
  MT: "Montana",
  NE: "Nebraska",
  NV: "Nevada",
  NH: "New Hampshire",
  NJ: "New Jersey",
  NM: "New Mexico",
  NY: "New York",
  NC: "North Carolina",
  ND: "North Dakota",
  OH: "Ohio",
  OK: "Oklahoma",
  OR: "Oregon",
  PA: "Pennsylvania",
  RI: "Rhode Island",
  SC: "South Carolina",
  SD: "South Dakota",
  TN: "Tennessee",
  TX: "Texas",
  UT: "Utah",
  VT: "Vermont",
  VA: "Virginia",
  WA: "Washington",
  WV: "West Virginia",
  WI: "Wisconsin",
  WY: "Wyoming",
  DC: "District of Columbia",
  PR: "Puerto Rico",
  GU: "Guam",
  VI: "U.S. Virgin Islands",
  AS: "American Samoa",
  MP: "Northern Mariana Islands",
  US: "United States",
};

/** A state's name; an unknown code is shown as itself. */
export function stateName(code: string): string {
  return STATE_NAMES[code] ?? code;
}

const OFFICE_LABELS: Record<Office, string> = { P: "President", S: "Senate", H: "House" };

/** "President", "Senate" or "House". */
export function officeLabel(office: Office): string {
  return OFFICE_LABELS[office];
}

/** Whether an office is one of the three `officeLabel` names: a state has others (`mayor`). */
export function isOffice(office: string): office is Office {
  return Object.hasOwn(OFFICE_LABELS, office);
}

function ordinal(n: number): string {
  const tens = n % 100;
  if (tens >= 11 && tens <= 13) return `${n}th`;
  return `${n}${{ 1: "st", 2: "nd", 3: "rd" }[n % 10] ?? "th"}`;
}

type RaceKey = Pick<RaceSummary, "office" | "state" | "district" | "is_special">;

/** A race within its office: "President", "Nebraska special", "Maryland 5th", "Alaska at-large". */
export function raceLabel({ office, state, district, is_special }: RaceKey): string {
  if (office === "P") return "President";
  const place =
    office === "S"
      ? stateName(state)
      : `${stateName(state)} ${Number(district) === 0 ? "at-large" : ordinal(Number(district))}`;
  return is_special ? `${place} special` : place;
}

// Words a title keeps in lower case, as the race's name in search has them (search_entity.sql).
const SMALL_WORDS = new Set(["and", "of", "the"]);

const titled = (words: string[]) =>
  words
    .map((word) => (SMALL_WORDS.has(word) ? word : word.charAt(0).toUpperCase() + word.slice(1)))
    .join(" ");

/** A state's own office: "House", "Governor's Council", "Register of Deeds". */
export function stateOfficeLabel(office: string): string {
  if (isOffice(office)) return officeLabel(office);
  return office === "governors_council" ? "Governor's Council" : titled(office.split("_"));
}

// A state race's slug, which names its district: `ma/2024/house/3rd-suffolk`,
// `ma/2024/house/6th-worcester-special`.
const STATE_SLUG = /^[a-z]{2}\/\d{4}\/([a-z-]+)\/([a-z0-9-]+?)(-special)?$/;

/** Whether a race's slug is a state's, not a federal race's. */
export const isStateSlug = (slug: string) => STATE_SLUG.test(slug);

/** The office segment of a state race's slug, which its section of a cycle page is named by. */
export const stateOfficeSegment = (slug: string) => slug.split("/")[2];

/** A state's race within its office: "3rd Suffolk", "6th Worcester special", "Governor". */
export function stateRaceLabel(slug: string): string {
  const match = STATE_SLUG.exec(slug);
  if (!match) return slug;
  const place = titled(match[2].split("-"));
  return match[3] ? `${place} special` : place;
}

const SLUG_OFFICES: Record<string, Office> = { president: "P", senate: "S", house: "H" };

// A race's slug (`gold.race.slug`): `2024/senate/MD`, `2024/house/MD-05`,
// `2024/senate/NE-special`.
const SLUG = /^\d{4}\/(president|senate|house)\/([A-Z]{2})(?:-(\d{2}))?(-special)?$/;

/**
 * A race named from its slug, without the cycle: "Senate · Maryland", a state's "House · 3rd
 * Suffolk" or, for a statewide office, "Governor"; else the slug itself.
 */
export function raceSlugLabel(slug: string): string {
  const inState = STATE_SLUG.exec(slug);
  if (inState) {
    const [, segment] = inState;
    const place = stateRaceLabel(slug);
    if (segment === "statewide") return place;
    return `${stateOfficeLabel(segment.replaceAll("-", "_"))} · ${place}`;
  }
  const match = SLUG.exec(slug);
  if (!match) return slug;
  const [, segment, state, district = "00", special] = match;
  const office = SLUG_OFFICES[segment];
  if (office === "P") return "President";
  const seat = raceLabel({ office, state, district, is_special: !!special });
  return `${officeLabel(office)} · ${seat}`;
}
