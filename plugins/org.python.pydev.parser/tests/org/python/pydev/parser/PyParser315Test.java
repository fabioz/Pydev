package org.python.pydev.parser;

import java.util.Iterator;
import java.util.List;

import org.python.pydev.core.IGrammarVersionProvider;
import org.python.pydev.core.IPythonNature;
import org.python.pydev.core.IPythonNature.Versions;
import org.python.pydev.parser.grammar315.PythonGrammar315;
import org.python.pydev.parser.jython.SimpleNode;
import org.python.pydev.parser.jython.ast.Name;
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
