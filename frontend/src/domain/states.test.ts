import { describe, expect, it } from "vitest";
import { RACES } from "../test/fixtures";
import {
  isOffice,
  officeLabel,
  raceLabel,
  raceSlugLabel,
  stateName,
  stateOfficeLabel,
  stateRaceLabel,
} from "./states";

describe("race labels", () => {
  it("labels the five fixture races within their office", () => {
    expect(RACES.map(raceLabel)).toEqual([
      "President",
      "Maryland",
      "Nebraska special",
      "Maryland 5th",
      "Maryland 8th",
    ]);
  });

  it("labels an at-large district, a territory's delegate and the teens", () => {
    const house = { office: "H" as const, is_special: false };
    expect(raceLabel({ ...house, state: "AK", district: "00" })).toBe("Alaska at-large");
    expect(raceLabel({ ...house, state: "PR", district: "00" })).toBe("Puerto Rico at-large");
    expect(raceLabel({ ...house, state: "NY", district: "12" })).toBe("New York 12th");
    expect(raceLabel({ ...house, state: "TX", district: "22" })).toBe("Texas 22nd");
    expect(raceLabel({ ...house, state: "CA", district: "01", is_special: true })).toBe(
      "California 1st special",
    );
  });

  it("names states, falls back to the code and names offices", () => {
    expect(stateName("US")).toBe("United States");
    expect(stateName("ZZ")).toBe("ZZ");
    expect(officeLabel("S")).toBe("Senate");
  });

  it("tells a federal office from a word only a state has", () => {
    expect(["H", "S", "P"].every(isOffice)).toBe(true);
    expect(isOffice("mayor")).toBe(false);
    expect(isOffice("toString")).toBe(false);
  });

  it("labels a race from its slug, and shows a slug it cannot read as itself", () => {
    expect(RACES.map((race) => raceSlugLabel(race.slug))).toEqual([
      "President",
      "Senate · Maryland",
      "Senate · Nebraska special",
      "House · Maryland 5th",
      "House · Maryland 8th",
    ]);
    expect(raceSlugLabel("2024/governor/MD")).toBe("2024/governor/MD");
  });

  it("names a state's own offices and its races from their slugs", () => {
    expect(["H", "governors_council", "register_of_deeds", "mayor"].map(stateOfficeLabel)).toEqual([
      "House",
      "Governor's Council",
      "Register of Deeds",
      "Mayor",
    ]);
    expect(stateRaceLabel("ma/2024/senate/1st-plymouth-and-norfolk")).toBe(
      "1st Plymouth and Norfolk",
    );
    expect(stateRaceLabel("ma/2024/house/6th-worcester-special")).toBe("6th Worcester special");
    expect(raceSlugLabel("ma/2024/governors-council/1st-district")).toBe(
      "Governor's Council · 1st District",
    );
    expect(raceSlugLabel("ma/2022/statewide/secretary-of-state")).toBe("Secretary of State");
  });
});
