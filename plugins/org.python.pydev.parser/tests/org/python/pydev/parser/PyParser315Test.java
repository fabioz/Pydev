package org.python.pydev.parser;

import java.util.Iterator;
import java.util.List;

import org.python.pydev.core.IGrammarVersionProvider;
import org.python.pydev.core.IPythonNature;
import org.python.pydev.core.IPythonNature.Versions;
import org.python.pydev.parser.grammar315.PythonGrammar315;
import org.python.pydev.parser.jython.SimpleNode;
import org.python.pydev.parser.jython.ast.Assign;
import org.python.pydev.parser.jython.ast.Call;
import org.python.pydev.parser.jython.ast.Comprehension;
import org.python.pydev.parser.jython.ast.DictComp;
import org.python.pydev.parser.jython.ast.Expr;
import org.python.pydev.parser.jython.ast.Import;
import org.python.pydev.parser.jython.ast.ImportFrom;
import org.python.pydev.parser.jython.ast.ListComp;
import org.python.pydev.parser.jython.ast.Module;
import org.python.pydev.parser.jython.ast.Name;
import org.python.pydev.parser.jython.ast.NameTok;
import org.python.pydev.parser.jython.ast.SetComp;
import org.python.pydev.parser.jython.ast.Starred;
import org.python.pydev.parser.jython.ast.Str;
import org.python.pydev.parser.jython.ast.TryExcept;
import org.python.pydev.parser.jython.ast.Tuple;
import org.python.pydev.parser.jython.ast.excepthandlerType;
import org.python.pydev.parser.visitors.scope.ASTEntry;
import org.python.pydev.parser.visitors.scope.SequencialASTIteratorVisitor;

public class PyParser315Test extends PyParserTestBase {

    public static void main(String[] args) {
        try {
            PyParser315Test test = new PyParser315Test();
            test.setUp();
            test.tearDown();
            System.out.println("Finished");
            junit.textui.TestRunner.run(PyParser315Test.class);
        } catch (Exception e) {
            e.printStackTrace();
        }
    }

    @Override
    protected void setUp() throws Exception {
        super.setUp();
        setDefaultVersion(IPythonNature.GRAMMAR_PYTHON_VERSION_3_15);
    }

    public void testVersionNumbersInclude315() {
        assertTrue(Versions.VERSION_NUMBERS.contains("3.15"));
    }

    public void testLatestVersionNumberIs315() {
        assertEquals("3.15", Versions.LATEST_VERSION_NUMBER);
    }

    public void testPythonVersionLatestIs315() {
        assertEquals(IPythonNature.PYTHON_VERSION_3_15, Versions.PYTHON_VERSION_LATEST);
    }

    public void testPythonVersionConstant() {
        assertEquals("python 3.15", IPythonNature.PYTHON_VERSION_3_15);
    }

    public void testGrammarVersionsRepIncludes315() {
        assertTrue(IGrammarVersionProvider.grammarVersionsRep.contains("3.15"));
    }

    public void testGrammarVersionToRep() {
        assertEquals("3.15",
                IGrammarVersionProvider.grammarVersionToRep.get(IPythonNature.GRAMMAR_PYTHON_VERSION_3_15));
    }

    public void testLatestGrammarIs315() {
        assertEquals(IPythonNature.GRAMMAR_PYTHON_VERSION_3_15, IGrammarVersionProvider.LATEST_GRAMMAR_PY3_VERSION);
    }

    public void testCreateGrammarUsesPythonGrammar315() {
        IGrammar grammar = PyParser.createGrammar(true, IPythonNature.GRAMMAR_PYTHON_VERSION_3_15,
                "pass\n".toCharArray());
        assertTrue(grammar instanceof PythonGrammar315);
        assertEquals("grammar: Python 3.15", PyParser.getGrammarVersionStr(IPythonNature.GRAMMAR_PYTHON_VERSION_3_15));
    }

    public void testTypeVarSyntaxClass() {
        String s = """
                class myclass[T, Y:str]:
                    pass
                """;
        parseLegalDocStr(s);
    }

    public void testTypeVarSyntax() {
        String s = """
                def f315[T, Y:str](e: T) -> None: ...
                """;
        parseLegalDocStr(s);
    }

    public void testTypeVarSyntax2() {
        String s = """
                def f315[*X, **Y](e: T) -> None: ...
                """;
        parseLegalDocStr(s);
    }

    public void testTypeSyntax() {
        String s = """
                type Point[T, Y] = tuple[T, Y]
                """;
        parseLegalDocStr(s);
    }

    public void testTypeSyntax2() {
        String s = """
                type IntOrStr = int | str
                """;
        parseLegalDocStr(s);
    }

    public void testTypeNameStillValidSyntax() {
        String s = """
                print(type(int))
                """;
        parseLegalDocStr(s);
    }

    public void testUnparenthesizedMultiExcept() {
        String s = """
                try:
                    pass
                except TimeoutError, ConnectionRefusedError:
                    pass
                """;
        assertMultiExceptTuple(parseLegalDocStr(s), false, "TimeoutError", "ConnectionRefusedError");
    }

    public void testUnparenthesizedMultiExceptStar() {
        String s = """
                try:
                    pass
                except* ExceptionA, ExceptionB:
                    pass
                """;
        assertMultiExceptTuple(parseLegalDocStr(s), true, "ExceptionA", "ExceptionB");
    }

    public void testParenthesizedMultiExcept() {
        String s = """
                try:
                    pass
                except (TimeoutError, ConnectionRefusedError):
                    pass
                """;
        assertMultiExceptTuple(parseLegalDocStr(s), false, "TimeoutError", "ConnectionRefusedError");
    }

    public void testParenthesizedMultiExceptWithAs() {
        String s = """
                try:
                    pass
                except (TimeoutError, ConnectionRefusedError) as e:
                    pass
                """;
        TryExcept tryExcept = getTryExcept(parseLegalDocStr(s));
        excepthandlerType handler = tryExcept.handlers[0];
        assertFalse(handler.isExceptionGroup);
        assertTrue(handler.type instanceof Tuple);
        Tuple type = (Tuple) handler.type;
        assertEquals(2, type.elts.length);
        assertEquals("TimeoutError", ((Name) type.elts[0]).id);
        assertEquals("ConnectionRefusedError", ((Name) type.elts[1]).id);
        assertTrue(handler.name instanceof Name);
        assertEquals("e", ((Name) handler.name).id);
    }

    public void testUnparenthesizedMultiExceptWithAsIllegal() {
        String s = """
                try:
                    pass
                except TimeoutError, ConnectionRefusedError as e:
                    pass
                """;
        parseILegalDocStr(s);
    }

    public void testUnparenthesizedMultiExceptStarWithAsIllegal() {
        String s = """
                try:
                    pass
                except* ExceptionA, ExceptionB as e:
                    pass
                """;
        parseILegalDocStr(s);
    }

    public void testTString() {
        parseLegalDocStr("a = t'some{string}'\n");
    }

    public void testTStringDoubleQuotes() {
        parseLegalDocStr("a = t\"Try some {variety} cheese!\"\n");
    }

    public void testTStringTriple() {
        parseLegalDocStr("""
                a = t'''
                multi
                {line}
                '''
                """);
    }

    public void testTStringEmpty() {
        parseLegalDocStr("""
                def fn():
                    if True:
                        return t""
                """);
    }

    public void testTStringWithConversionAndFormat() {
        parseLegalDocStr("a = t'{value!r:>10}'\n");
    }

    public void testTStringFlags() throws Exception {
        checkStr("t''", "", false, false, true, false, false);
        checkStr("t's'", "s", false, false, true, false, false);
        checkStr("T''", "", false, false, true, false, false);
        checkStr("tr''", "", false, false, true, false, true);
        checkStr("rt''", "", false, false, true, false, true);
        checkStr("f''", "", false, true, false, false, false);
        checkStr("fr''", "", false, true, false, false, true);
    }

    private void checkStr(String s, String expected, boolean binary, boolean fstring, boolean tstring,
            boolean unicode, boolean raw) {
        SequencialASTIteratorVisitor visitor = SequencialASTIteratorVisitor.create(parseLegalDocStr(s), true);
        List<ASTEntry> asList = visitor.getAsList(Str.class);
        assertEquals(1, asList.size());
        ASTEntry entry = asList.iterator().next();
        Str str = (Str) entry.node;
        assertEquals(binary, str.binary);
        assertEquals(fstring, str.fstring);
        assertEquals(tstring, str.tstring);
        assertEquals(unicode, str.unicode);
        assertEquals(raw, str.raw);
        assertEquals(expected, str.s);
    }

    // --- PEP 798: unpacking in comprehensions ---

    public void testStarredListComp() {
        Module m = (Module) parseLegalDocStr("x = [*L for L in lists]\n");
        Assign assign = (Assign) m.body[0];
        assertTrue(assign.value instanceof ListComp);
        ListComp listComp = (ListComp) assign.value;
        assertEquals(ListComp.ListCtx, listComp.ctx);
        assertTrue(listComp.elt instanceof Starred);
        Starred starred = (Starred) listComp.elt;
        assertEquals("L", ((Name) starred.value).id);
        assertEquals(1, listComp.generators.length);
        assertEquals("L", ((Name) ((Comprehension) listComp.generators[0]).target).id);
    }

    public void testStarredSetComp() {
        Module m = (Module) parseLegalDocStr("x = {*s for s in sets}\n");
        Assign assign = (Assign) m.body[0];
        assertTrue(assign.value instanceof SetComp);
        SetComp setComp = (SetComp) assign.value;
        assertTrue(setComp.elt instanceof Starred);
        assertEquals("s", ((Name) ((Starred) setComp.elt).value).id);
        assertEquals(1, setComp.generators.length);
        assertEquals("s", ((Name) ((Comprehension) setComp.generators[0]).target).id);
    }

    public void testStarredGeneratorExp() {
        Module m = (Module) parseLegalDocStr("x = (*it for it in its)\n");
        Assign assign = (Assign) m.body[0];
        assertTrue(assign.value instanceof ListComp);
        ListComp genExp = (ListComp) assign.value;
        assertEquals(ListComp.TupleCtx, genExp.ctx);
        assertTrue(genExp.elt instanceof Starred);
        assertEquals("it", ((Name) ((Starred) genExp.elt).value).id);
        assertEquals(1, genExp.generators.length);
        assertEquals("it", ((Name) ((Comprehension) genExp.generators[0]).target).id);
    }

    public void testStarredListCompNestedAndIf() {
        parseLegalDocStr("[*L for group in groups if group for L in group]\n");
    }

    public void testStarredAsyncComprehensions() {
        parseLegalDocStr("""
                async def f():
                    [*a async for a in agen()]
                    {*a async for a in agen()}
                    {**a async for a in agen()}
                    (*a async for a in agen())
                """);
    }

    public void testStarredGenExpAsSoleCallArg() {
        Module m = (Module) parseLegalDocStr("f(*x for x in it)\n");
        Expr expr = (Expr) m.body[0];
        assertTrue(expr.value instanceof Call);
        Call call = (Call) expr.value;
        assertEquals(1, call.args.length);
        assertNull(call.starargs);
        assertTrue(call.args[0] instanceof ListComp);
        ListComp genExp = (ListComp) call.args[0];
        assertTrue(genExp.elt instanceof Starred);
        assertEquals("x", ((Name) ((Starred) genExp.elt).value).id);
    }

    public void testStarredWalrusInGeneratorExp() {
        parseLegalDocStr("(*(y := [i, i + 1]) for i in (0, 2, 4))\n");
    }

    public void testNonTopLevelStarIsNotUnpackingComp() {
        // Call with *args inside the element is a normal comprehension, not PEP 798 unpacking.
        Module m = (Module) parseLegalDocStr("x = [f(*L) for L in lists]\n");
        Assign assign = (Assign) m.body[0];
        ListComp listComp = (ListComp) assign.value;
        assertFalse(listComp.elt instanceof Starred);
        assertTrue(listComp.elt instanceof Call);
    }

    public void testMixedDictUnpackAndKeyValueCompIllegal() {
        parseILegalDocStr("{**d, k: v for d in dicts}\n");
    }

    public void testParenthesizedStarTupleInListCompIsNotUnpacking() {
        // (*L,) is a tuple element, not a top-level unpacking comprehension.
        Module m = (Module) parseLegalDocStr("x = [(*L,) for L in lists]\n");
        Assign assign = (Assign) m.body[0];
        ListComp listComp = (ListComp) assign.value;
        assertFalse(listComp.elt instanceof Starred);
        assertTrue(listComp.elt instanceof Tuple);
    }

    public void testDoubleStarredDictComp() {
        Module m = (Module) parseLegalDocStr("x = {**d for d in dicts}\n");
        Assign assign = (Assign) m.body[0];
        assertTrue("Expected DictComp, got: " + assign.value.getClass().getSimpleName(),
                assign.value instanceof DictComp);
        DictComp dictComp = (DictComp) assign.value;
        assertTrue(dictComp.key instanceof Name);
        assertEquals("d", ((Name) dictComp.key).id);
        assertNull(dictComp.value);
        assertEquals(1, dictComp.generators.length);
        assertEquals("d", ((Name) ((Comprehension) dictComp.generators[0]).target).id);
    }

    // --- PEP 810: lazy import syntax ---

    public void testLazyImport() {
        Module m = (Module) parseLegalDocStr("lazy import json\n");
        assertTrue(m.body[0] instanceof Import);
        Import imp = (Import) m.body[0];
        assertTrue(imp.is_lazy);
        assertEquals(1, imp.names.length);
        assertEquals("json", ((NameTok) imp.names[0].name).id);
    }

    public void testLazyImportFrom() {
        Module m = (Module) parseLegalDocStr("lazy from pathlib import Path\n");
        assertTrue(m.body[0] instanceof ImportFrom);
        ImportFrom imp = (ImportFrom) m.body[0];
        assertTrue(imp.is_lazy);
        assertEquals("pathlib", ((NameTok) imp.module).id);
        assertEquals(1, imp.names.length);
        assertEquals("Path", ((NameTok) imp.names[0].name).id);
    }

    public void testEagerImportIsNotLazy() {
        Module m = (Module) parseLegalDocStr("import json\n");
        Import imp = (Import) m.body[0];
        assertFalse(imp.is_lazy);
    }

    public void testEagerImportFromIsNotLazy() {
        Module m = (Module) parseLegalDocStr("from pathlib import Path\n");
        ImportFrom imp = (ImportFrom) m.body[0];
        assertFalse(imp.is_lazy);
    }

    public void testLazyAsIdentifier() {
        parseLegalDocStr("lazy = 1\n");
        parseLegalDocStr("print(lazy)\n");
        parseLegalDocStr("def lazy():\n    pass\n");
    }

    public void testLazyImportInsideWith() {
        Module m = (Module) parseLegalDocStr("""
                with context:
                    lazy import json
                """);
        SequencialASTIteratorVisitor visitor = SequencialASTIteratorVisitor.create(m, true);
        List<ASTEntry> imports = visitor.getAsList(Import.class);
        assertEquals(1, imports.size());
        assertTrue(((Import) imports.get(0).node).is_lazy);
    }

    public void testLazyImportInsideIf() {
        parseLegalDocStr("""
                if True:
                    lazy import json
                """);
    }

    public void testLazyImportInsideFunctionIllegal() {
        parseILegalDocStr("""
                def foo():
                    lazy import json
                """);
    }

    public void testLazyImportInsideClassIllegal() {
        parseILegalDocStr("""
                class Bar:
                    lazy import json
                """);
    }

    public void testLazyImportInsideTryIllegal() {
        parseILegalDocStr("""
                try:
                    lazy import json
                except ImportError:
                    pass
                """);
    }

    public void testLazyImportInsideExceptIllegal() {
        parseILegalDocStr("""
                try:
                    pass
                except ImportError:
                    lazy import json
                """);
    }

    public void testLazyImportInsideFinallyIllegal() {
        parseILegalDocStr("""
                try:
                    pass
                finally:
                    lazy import json
                """);
    }

    public void testLazyFromStarImportIllegal() {
        parseILegalDocStr("lazy from json import *\n");
    }

    public void testLazyFromFutureImportIllegal() {
        parseILegalDocStr("lazy from __future__ import annotations\n");
    }

    private static TryExcept getTryExcept(SimpleNode ast) {
        SequencialASTIteratorVisitor visitor = SequencialASTIteratorVisitor.create(ast, true);
        Iterator<ASTEntry> it = visitor.getIterator(TryExcept.class);
        assertTrue(it.hasNext());
        return (TryExcept) it.next().node;
    }

    private static Tuple assertMultiExceptTuple(SimpleNode ast, boolean exceptionGroup, String... names) {
        TryExcept tryExcept = getTryExcept(ast);
        assertEquals(1, tryExcept.handlers.length);
        excepthandlerType handler = tryExcept.handlers[0];
        assertEquals(exceptionGroup, handler.isExceptionGroup);
        assertNull(handler.name);
        assertTrue(handler.type instanceof Tuple);
        Tuple type = (Tuple) handler.type;
        assertEquals(names.length, type.elts.length);
        for (int i = 0; i < names.length; i++) {
            assertTrue(type.elts[i] instanceof Name);
            assertEquals(names[i], ((Name) type.elts[i]).id);
        }
        return type;
    }
}
