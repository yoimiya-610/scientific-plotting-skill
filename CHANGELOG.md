# Changelog

## 1.0.0

### Data fidelity

- Preserve zero-padded identifiers and nullable integer timestamps, use round-trip CSV parsing and distinguish cell errors from uncached XLSX formulas. Detect duplicate JSON keys, mixed observation markers and nonfinite values.
- Report input errors individually, support explicit decimal separators and text columns, stream large delimited files and read selected HDF5 or NPY rows.
- Keep documented CV gaps open and verify the EIS ordinate against the rendered artists and the derived table. Generate captions from actual protocols and counts.

### Presentation and delivery

- Add optional project preferences, per-sample overrides, CJK fallback, separate transparent PNGs and a machine-readable export report.
- Detect clipped PDF pages, empty SVG text, blank rasters, missing glyphs, some obscured data and observations outside the selected axis limits. Preserve existing panel titles. Provide grayscale checks and labeled facets.
- Use one active style across the module and file CLI. Roll back earlier file writes on a caught publication failure.

### Reproducibility

- Publish the seven-figure generators, six additional synthetic cases, a natural-language evaluation, dependency lock, portable regression tests and a three-OS workflow.
- Distribute under the [MIT License](LICENSE).
