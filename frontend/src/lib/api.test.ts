import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";

// We import after the fetch mock is set up in beforeEach.
let api: typeof import("./api");

beforeEach(async () => {
  vi.stubGlobal("fetch", vi.fn());
  api = await import("./api");
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("getGraph", () => {
  it("adapts backend categories[] into singular category on each node", async () => {
    const backendPayload = {
      nodes: [
        {
          id: "abc",
          label: "owner/repo",
          categories: ["AI/ML", "LLM"],
          technologies: ["FastAPI"],
          language: "Python",
          stars: 1234,
        },
      ],
      edges: [],
    };
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(
      jsonResponse(backendPayload),
    );

    const out = await api.getGraph({ min_strength: 0.5, limit: 300 });
    expect(out.nodes).toHaveLength(1);
    const n = out.nodes[0];
    expect(n.full_name).toBe("owner/repo");
    expect(n.category).toBe("AI/ML");          // ← singular, derived
    expect(n.categories).toEqual(["AI/ML", "LLM"]);
    expect(n.stars).toBe(1234);
  });

  it("falls back to label when full_name is missing", async () => {
    const payload = {
      nodes: [{ id: "x", label: "owner/x", stars: 0, categories: [] }],
      edges: [],
    };
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(jsonResponse(payload));
    const out = await api.getGraph({ min_strength: 0.5 });
    expect(out.nodes[0].full_name).toBe("owner/x");
  });

  it("returns empty arrays when backend returns nothing", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(
      jsonResponse({ nodes: [], edges: [] }),
    );
    const out = await api.getGraph({ min_strength: 0.5 });
    expect(out.nodes).toEqual([]);
    expect(out.edges).toEqual([]);
  });
});

describe("getNeighbors", () => {
  it("transforms {nodes, edges} into {neighbors: [{repo, relation}]}", async () => {
    const root = "11111111-1111-1111-1111-111111111111";
    const other = "22222222-2222-2222-2222-222222222222";
    const payload = {
      nodes: [
        { id: root, label: "you/root", stars: 10, categories: ["A"] },
        { id: other, label: "neigh/bor", stars: 5, categories: ["B"] },
      ],
      edges: [
        {
          source: root,
          target: other,
          type: "complementary",
          strength: 0.82,
          reasoning: "shared deps",
        },
      ],
    };
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(jsonResponse(payload));

    const out = await api.getNeighbors(root);
    expect(out.neighbors).toHaveLength(1);
    const item = out.neighbors[0];
    expect(item.repo.id).toBe(other);
    expect(item.repo.full_name).toBe("neigh/bor");
    expect(item.relation.type).toBe("complementary");
    expect(item.relation.strength).toBe(0.82);
    expect(item.relation.reasoning).toBe("shared deps");
  });

  it("dedupes neighbors that appear in multiple edges", async () => {
    const root = "aaaa";
    const other = "bbbb";
    const payload = {
      nodes: [
        { id: root, label: "u/root", stars: 1, categories: [] },
        { id: other, label: "u/o", stars: 1, categories: [] },
      ],
      edges: [
        { source: root, target: other, type: "complementary", strength: 0.9 },
        { source: other, target: root, type: "alternative", strength: 0.7 },
      ],
    };
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(jsonResponse(payload));

    const out = await api.getNeighbors(root);
    expect(out.neighbors).toHaveLength(1); // deduped to first occurrence
  });
});

describe("request error handling", () => {
  it("throws on non-2xx", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(
      new Response("nope", { status: 500 }),
    );
    await expect(api.getStats()).rejects.toThrow(/HTTP 500/);
  });
});

describe("listRepos", () => {
  it("serialises filters into the query string", async () => {
    const payload = { items: [], total: 0, limit: 50, offset: 0, has_more: false };
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(jsonResponse(payload));

    await api.listRepos({
      search: "rust",
      language: "Rust",
      sort: "stars",
      limit: 25,
      offset: 50,
    });

    const calledWith = (fetch as ReturnType<typeof vi.fn>).mock.calls[0][0] as string;
    expect(calledWith).toContain("search=rust");
    expect(calledWith).toContain("language=Rust");
    expect(calledWith).toContain("sort=stars");
    expect(calledWith).toContain("limit=25");
    expect(calledWith).toContain("offset=50");
  });
});
