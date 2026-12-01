# Repository analysis

The index walks ordinary source files in deterministic order. It skips hidden and common dependency/build directories and avoids following symlinks and Windows junctions. A public GitHub source is shallow-cloned to a temporary directory with submodules and Git LFS downloads disabled. Source and metadata remain available in the browser session after the checkout is deleted.

- **Python** uses the standard-library AST for classes, functions, and declared imports. The resolver handles relative imports, package initializers, a conventional `src` or `Lib` root, and package-adjacent roots inferred from `__init__.py`.
- **JavaScript and TypeScript** use lexical extraction for common declarations, static imports, exports from another module, and literal `require()` and `import()` calls. Resolution handles relative paths, common file extensions, index files, and common JS-to-TS extension substitutions.
- **Other supported source languages** are indexed by path and line count. They support searchable paths and source windows.

Search uses a weighted inverted index over file names, paths, symbols, and imports. It splits camel case and underscores, weights rare terms, and usually demotes tests and examples unless the question asks for them. Qwen only receives the top ten matches and returns numeric candidate IDs and one allowed view. CodeLens validates every decision and maps the IDs back to indexed paths. The first result becomes the focus. It cannot retrieve a file omitted by the initial shortlist.

## File navigation replay

The repository page performs one bounded ranked search initially per submission (up to 100 results). An exact indexed path match is placed first. The same results provide the model shortlist and visible search choices. The latest navigation receipt stores ranks, up to ten bounded candidate payloads, the validated route, actual decision source, and any refinement or inspection locations. It does not retain source excerpts sent to the model. It is cleared when a different repository is indexed or when the query is cleared and submitted. Selecting a file outside the receipt does not imply Qwen inspected it. Replay renders a separate indexed source window of at most nine lines and 1,400 characters, with an indexed declaration highlighted when available. On an inspection step, the preview switches to the inspected file and highlights up to nine lines of the recorded source range. Open inspected lines shows the range in Source. Switching views or playing the receipt invokes no model and runs no repository code.

## Meaning of an edge

An arrow `A → B` means CodeLens resolved an import declared in A to local source file B. Edges can appear even when an import is conditional. Graphs cover one to three hops with a cap of 45 files and 220 edges. Use **Imports** or **Imported by** to narrow a dense graph, and click a file to move the focus. The graph supports mouse and touch panning, zoom controls, Fit all, and keyboard activation. Hover or focus a node to see the visible imports in each direction. Select a file arrow to open the first resolved import in Source. For a two-way arrow, choose which file's import to open. Folder arrows summarize multiple file imports.

**Files that may be affected** counts distinct files that import the focus directly or through at least one other file. A file with both kinds of path is counted as a direct importer. The count covers the indexed graph, including paths beyond the displayed hop limit, and describes static relationships.

Choose **Folders** to group files by their immediate parent directory. Each arrow counts resolved file-to-file edges crossing between those folders, and thicker arrows indicate more edges. Select a folder to refocus, then use **Open file graph for this folder** to inspect individual imports. Folder-mode depth counts folder hops.

Choose **Walkthrough** to start at the focused file and reveal its indexed neighborhood one hop at a time. Use Play, Back, Next, or the hop slider. Direction and depth still apply, and selecting a revealed file begins a new walkthrough from there.

## Limits

- Indexing covers up to 30,000 supported files and 128 MB of scanned source, with a 512 KB per-file cap. A browser session keeps its index in memory until it is replaced or the session expires. Source windows show up to 120 lines or 20,000 characters at a time. The index is a snapshot. Reindex a changed checkout.
- A missing edge can reflect an external dependency, build-time alias, generated module, unsupported resolver, parser error, dynamic code, or index bound. The graph does not measure runtime calls, execution frequency, or transitive package dependencies. JavaScript extraction approximates syntax and can misread uncommon constructs.
- Repository URLs must use public GitHub HTTPS. Initial checkout time and disk use depend on the upstream tree. The clone has a 90-second timeout. Repository contents may contain sensitive metadata. This application is intended for work on a trusted local machine using loopback services.
- Trusted Python playback captures the snippet's main-thread source frames. Line events report state before the highlighted line executes. Values are bounded snapshots, and change markers compare observations of the same frame. Per-execution limits include five seconds, 500 trace events, 8,000 output characters, and bounded local values. Native extensions and code outside the snippet are not traced. The child process has local account permissions and is unsuitable for executing code supplied by untrusted users.

The agent can request up to two indexed search or read-only excerpt actions before it must finish. Source comes from the in-memory indexed snapshot; paths are resolved from current candidate IDs. Replay records action provenance and never executes repository code.
