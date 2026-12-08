# AGENTS.md — Adding support for a new Python version

Full support means three layers, in this order:

1. **Debugger** (`pydevd`)
2. **Syntax / AST** (grammar + shared AST)
3. **Code analysis** (visitors + versioned tests)

Do not skip ahead: analysis depends on the AST the grammar produces; the debugger is independent but is the first support surface users hit.

---

## 1. Debugger

Root: `plugins/org.python.pydev.core/pysrc/`

### Version gates

- Add `IS_PYxyz_OR_GREATER` (and any version-specific flags) in `_pydevd_bundle/pydevd_constants.py`.
- Extend attach version detection in `pydevd_attach_to_process/common/py_version.hpp`.

### Speedups / runtime hooks

Update as needed for the new CPython:

- Cython speedups (regenerated via build)
- `sys.monitoring` paths (3.12+)
- Frame-eval / other version-gated tracing

### Rebuild and verify

- Rebuild Cython / generated debugger artifacts with `build_tools/build.py` (from `pysrc/`; commit generated `.pyx` / `.c` as required).
- Details: `plugins/org.python.pydev.core/pysrc/README.md` and `build_tools/pydevd_release_process.txt`.
- Extend debugger CI / tests for the new interpreter version.

---

## 2. Syntax / AST

Canonical walkthrough: `plugins/org.python.pydev.parser/src/org/python/pydev/parser/HowToWorkWithGrammar.java`.

### Register the version (always)

In `rootproject/codegen_helper.py`:

- Append the version to `python_versions_base` (e.g. `'3.14'`).
- Add a `grammar_parser_map` entry (`'3_14' → 'PythonGrammarNNN'`).

Then regenerate version enums / wiring:

```bash
python -m dev codegen
```

(from `rootproject/`; requires `cogapp`). This updates cog regions in files such as `IGrammarVersionProvider.java`, `PythonNature.java`, `PyParser.java`, and `IPythonNature.java`.

### If syntax is unchanged vs the previous minor

Map the new version onto the existing grammar (same pattern as 3.13 → `PythonGrammar312`). No new `grammarNNN/` package.

### If there is new syntax

1. Add or update `plugins/org.python.pydev.parser/src/org/python/pydev/parser/grammarNNN/`:
   - Edit `python.jjt_template` (not `python.jjt` by hand).
   - Update `TreeBuilderNNN` (and shared helpers under `grammarcommon/` as needed).
2. Generate `python.jjt` via `grammarcommon/make_replace.py`.
3. Regenerate JavaCC grammars with ant `grammarcommon/build_all.xml` (or the per-grammar `build.xml` while iterating).
4. If new AST shapes are required:
   - Extend `plugins/org.python.pydev.parser/src/org/python/pydev/parser/jython/ast/Python.asdl`.
   - Regenerate nodes with `asdl_java.py`.
5. Add parser coverage: `PyParserNNNTest` under `plugins/org.python.pydev.parser/tests/org/python/pydev/parser/`.

All grammars share one AST (`org.python.pydev.parser.jython.ast`); new constructs are new node types or fields used only by newer grammars.

---

## 3. Code analysis

`VisitorBase` defaults are not enough where semantics matter (definitions, completions, occurrences, scopes).

When the AST gains nodes (or meaningful new fields):

- Teach analysis visitors under `plugins/com.python.pydev.analysis/` (e.g. scope / occurrence visitors).
- Teach definition / completion visitors under `plugins/org.python.pydev.ast/` (e.g. `FindDefinitionModelVisitor`, `GlobalModelVisitor`, related adapters).
- Add versioned tests, e.g.:
  - `OccurrencesAnalyzerPyNNNTest` in `plugins/org.python.pydev/tests_analysis/com/python/pydev/analysis/`
  - Parser / completion tests that exercise the new constructs

Use recent versioned tests (`OccurrencesAnalyzerPy312Test`, `PyParser312Test`, type-alias / match coverage) as templates.

---

## Checklist

- [ ] Debugger: version constants in `pydevd_constants.py` and `py_version.hpp`
- [ ] Debugger: Cython / `sys.monitoring` / frame-eval updated if required; `build_tools/build.py` run; tests/CI include the new version
- [ ] Syntax: version in `codegen_helper.py` (`python_versions_base` + `grammar_parser_map`); `python -m dev codegen`
- [ ] Syntax: either mapped to an existing `PythonGrammarNNN`, or new grammar + TreeBuilder + JavaCC regen
- [ ] Syntax: `Python.asdl` / `asdl_java.py` if new nodes; `PyParserNNNTest` added
- [ ] Analysis: visitors handle new nodes; versioned analyzer/parser tests pass

See `HowToWorkWithGrammar.java` for grammar internals and `plugins/org.python.pydev.core/pysrc/README.md` for debugger build notes.


## Comment on change

Add to `plugins/com.python.pydev.docs/release_email.txt` the change that was done in a way that short, concise and is readable by final users.
Note: If the change is something internal it should not be added there.