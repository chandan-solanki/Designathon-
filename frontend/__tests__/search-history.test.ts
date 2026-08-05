import { beforeEach, describe, expect, it } from "vitest";

import {
  clearRecentSearches,
  getRecentSearches,
  getSavedSearches,
  isSearchSaved,
  pushRecentSearch,
  saveSearch,
  unsaveSearch,
} from "@/lib/search-history";

const USER = "user-1";

beforeEach(() => {
  window.localStorage.clear();
});

describe("search-history", () => {
  it("pushRecentSearch adds newest-first and de-duplicates a repeated query", () => {
    pushRecentSearch(USER, "remote work", 5);
    pushRecentSearch(USER, "expense policy", 5);
    pushRecentSearch(USER, "remote work", 10);

    const recent = getRecentSearches(USER);
    expect(recent.map((e) => e.query)).toEqual(["remote work", "expense policy"]);
    expect(recent[0].topK).toBe(10);
  });

  it("pushRecentSearch ignores a blank query", () => {
    pushRecentSearch(USER, "   ", 5);
    expect(getRecentSearches(USER)).toHaveLength(0);
  });

  it("clearRecentSearches empties the list without touching saved searches", () => {
    pushRecentSearch(USER, "remote work", 5);
    saveSearch(USER, "expense policy", 5);

    clearRecentSearches(USER);

    expect(getRecentSearches(USER)).toHaveLength(0);
    expect(getSavedSearches(USER)).toHaveLength(1);
  });

  it("saveSearch / unsaveSearch / isSearchSaved round-trip", () => {
    expect(isSearchSaved(USER, "remote work")).toBe(false);

    saveSearch(USER, "remote work", 5);
    expect(isSearchSaved(USER, "remote work")).toBe(true);
    expect(getSavedSearches(USER)).toHaveLength(1);

    unsaveSearch(USER, "remote work");
    expect(isSearchSaved(USER, "remote work")).toBe(false);
    expect(getSavedSearches(USER)).toHaveLength(0);
  });

  it("scopes history per user", () => {
    pushRecentSearch("user-a", "policy A", 5);
    pushRecentSearch("user-b", "policy B", 5);

    expect(getRecentSearches("user-a").map((e) => e.query)).toEqual(["policy A"]);
    expect(getRecentSearches("user-b").map((e) => e.query)).toEqual(["policy B"]);
  });
});
