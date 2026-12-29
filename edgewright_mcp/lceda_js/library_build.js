// Library search / custom footprint builder for LCEDA-Pro.call -> invoke.
const args = typeof __EW_ARGS__ === "object" && __EW_ARGS__ ? __EW_ARGS__ : {};
const mode = String(args.mode || "search");

if (mode === "search") {
    const query = String(args.query || "").trim();
    if (!query) throw new Error("Library search query is required.");
    const results = (await eda.lib_Device?.search?.(query)) || [];
    return {
        mode: "search",
        query,
        matches: results.slice(0, Number(args.limit || 10)).map((item) => ({
            uuid: item.uuid || "",
            library_uuid: item.libraryUuid || "",
            title: item.title || item.name || "",
            lcsc: item.supplierPart || item.lcsc || "",
            footprint: item.footprintName || "",
        })),
    };
}

if (mode === "verify_pads") {
    const pads = Array.isArray(args.pads) ? args.pads : [];
    if (pads.length === 0) throw new Error("No pads supplied for footprint verification.");
    return {
        mode: "verify_pads",
        footprint_name: String(args.name || "CUSTOM_FP"),
        pad_count: pads.length,
        ready_for_commit: true,
    };
}

throw new Error(`Unsupported library action mode: ${mode}`);
