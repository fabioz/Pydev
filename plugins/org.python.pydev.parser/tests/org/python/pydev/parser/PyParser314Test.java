package org.python.pydev.parser;

import java.util.Iterator;
import java.util.List;

import org.python.pydev.core.IGrammarVersionProvider;
import org.python.pydev.core.IPythonNature;
import org.python.pydev.core.IPythonNature.Versions;
import org.python.pydev.parser.grammar314.PythonGrammar314;
import org.python.pydev.parser.jython.SimpleNode;
import org.python.pydev.parser.jython.ast.Name;
import org.python.pydev.parser.jython.ast.Str;
import org.python.pydev.parser.jython.ast.TryExcept;
import org.python.pydev.parser.jython.ast.Tuple;
import org.python.pydev.parser.jython.ast.excepthandlerType;
import org.python.pydev.parser.visitors.scope.ASTEntry;
import org.python.pydev.parser.visitors.scope.SequencialASTIteratorVisitor;

public class PyParser314Test extends PyParserTestBase {

    public static void main(String[] args) {
        try {
            PyParser314Test test = new PyParser314Test();
            test.setUp();
            test.tearDown();
            System.out.println("Finished");
            junit.textui.TestRunner.run(PyParser314Test.class);
        } catch (Exception e) {
            e.printStackTrace();
        }
    }

    @Override
    protected void setUp() throws Exception {
        super.setUp();
        setDefaultVersion(IPythonNature.GRAMMAR_PYTHON_VERSION_3_14);
    }

    public void testVersionNumbersInclude314() {
        assertTrue(Versions.VERSION_NUMBERS.contains("3.14"));
    }

    public void testLatestVersionNumberIs314() {
        assertEquals("3.14", Versions.LATEST_VERSION_NUMBER);
    }

    public void testPythonVersionLatestIs314() {
        assertEquals(IPythonNature.PYTHON_VERSION_3_14, Versions.PYTHON_VERSION_LATEST);
    }

    public void testPythonVersionConstant() {
        assertEquals("python 3.14", IPythonNature.PYTHON_VERSION_3_14);
    }

    public void testGrammarVersionsRepIncludes314() {
        assertTrue(IGrammarVersionProvider.grammarVersionsRep.contains("3.14"));
    }

    public void testGrammarVersionToRep() {
        assertEquals("3.14",
                IGrammarVersionProvider.grammarVersionToRep.get(IPythonNature.GRAMMAR_PYTHON_VERSION_3_14));
    }

    public void testLatestGrammarIs314() {
        assertEquals(IPythonNature.GRAMMAR_PYTHON_VERSION_3_14, IGrammarVersionProvider.LATEST_GRAMMAR_PY3_VERSION);
    }

    public void testCreateGrammarUsesPythonGrammar314() {
        IGrammar grammar = PyParser.createGrammar(true, IPythonNature.GRAMMAR_PYTHON_VERSION_3_14,
                "pass\n".toCharArray());
        assertTrue(grammar instanceof PythonGrammar314);
        assertEquals("grammar: Python 3.14", PyParser.getGrammarVersionStr(IPythonNature.GRAMMAR_PYTHON_VERSION_3_14));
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
                def f314[T, Y:str](e: T) -> None: ...
                """;
        parseLegalDocStr(s);
    }

    public void testTypeVarSyntax2() {
        String s = """
                def f314[*X, **Y](e: T) -> None: ...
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

    public void testUnparenthesizedMultiExceptIllegalOn313() {
        String s = """
                try:
                    pass
                except TimeoutError, ConnectionRefusedError:
                    pass
                """;
        setDefaultVersion(IPythonNature.GRAMMAR_PYTHON_VERSION_3_13);
        try {
            parseILegalDocStr(s);
        } finally {
            setDefaultVersion(IPythonNature.GRAMMAR_PYTHON_VERSION_3_14);
        }
    }

    public void testUnparenthesizedMultiExceptTrailingComma() {
        String s = """
                try:
                    pass
                except TimeoutError, ConnectionRefusedError,:
                    pass
                """;
        Tuple type = assertMultiExceptTuple(parseLegalDocStr(s), false, "TimeoutError", "ConnectionRefusedError");
        assertTrue(type.endsWithComma);
    }

    public void testUnparenthesizedMultiExceptStarTrailingComma() {
        String s = """
                try:
                    pass
                except* ExceptionA, ExceptionB,:
                    pass
                """;
        Tuple type = assertMultiExceptTuple(parseLegalDocStr(s), true, "ExceptionA", "ExceptionB");
        assertTrue(type.endsWithComma);
    }

    public void testUnparenthesizedSingletonExceptTrailingComma() {
        String s = """
                try:
                    pass
                except TimeoutError,:
                    pass
                """;
        Tuple type = assertMultiExceptTuple(parseLegalDocStr(s), false, "TimeoutError");
        assertTrue(type.endsWithComma);
    }

    public void testUnparenthesizedSingletonExceptStarTrailingComma() {
        String s = """
                try:
                    pass
                except* ExceptionA,:
                    pass
                """;
        Tuple type = assertMultiExceptTuple(parseLegalDocStr(s), true, "ExceptionA");
        assertTrue(type.endsWithComma);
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

    public void testTStringTripleDouble() {
        parseLegalDocStr("""
                a = t\"\"\"
                multi
                {line}
                \"\"\"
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

    public void testTStringNestedBraces() {
        parseLegalDocStr("a = t'{{{test}}}'\n");
    }

    public void testTStringIllegalOn313() {
        String s = "a = t'some{string}'\n";
        setDefaultVersion(IPythonNature.GRAMMAR_PYTHON_VERSION_3_13);
        try {
            parseILegalDocStr(s);
        } finally {
            setDefaultVersion(IPythonNature.GRAMMAR_PYTHON_VERSION_3_14);
        }
    }

    public void testTStringInvalidPrefixFt() {
        parseILegalDocStr("a = ft'some'\n");
    }

    public void testTStringInvalidPrefixTf() {
        parseILegalDocStr("a = tf'some'\n");
    }

    public void testTStringInvalidPrefixBt() {
        parseILegalDocStr("a = bt'some'\n");
    }

    public void testTStringInvalidPrefixTb() {
        parseILegalDocStr("a = tb'some'\n");
    }

    public void testTStringInvalidPrefixUt() {
        parseILegalDocStr("a = ut'some'\n");
    }

    public void testTStringInvalidPrefixTu() {
        parseILegalDocStr("a = tu'some'\n");
    }

    public void testTStringImplicitConcatLegal() {
        parseLegalDocStr("a = t'a' t'b'\n");
        parseLegalDocStr("a = t\"a\" t\"b\"\n");
        parseLegalDocStr("a = t'Hello ' t'{name}'\n");
        parseLegalDocStr("a = rt'a' t'b'\n");
        parseLegalDocStr("a = T'a' t'b'\n");
    }

    public void testTStringImplicitConcatIllegalWithPlain() {
        parseILegalDocStr("a = t'a' 'b'\n");
        parseILegalDocStr("a = 'a' t'b'\n");
        parseILegalDocStr("a = t\"a\" \"b\"\n");
        parseILegalDocStr("a = \"a\" t\"b\"\n");
    }

    public void testTStringImplicitConcatIllegalWithFString() {
        parseILegalDocStr("a = t'a' f'b'\n");
        parseILegalDocStr("a = f'a' t'b'\n");
        parseILegalDocStr("a = t\"a\" f\"b\"\n");
    }

    public void testTStringImplicitConcatIllegalWithBytes() {
        parseILegalDocStr("a = t'a' b'b'\n");
        parseILegalDocStr("a = b'a' t'b'\n");
    }

    public void testTStringImplicitConcatIllegalWithRaw() {
        parseILegalDocStr("a = t'a' r'b'\n");
        parseILegalDocStr("a = r'a' t'b'\n");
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

    public void testTStringFlags() throws Exception {
        checkStr("t''", "", false, false, true, false, false);
        checkStr("t's'", "s", false, false, true, false, false);
        checkStr("T''", "", false, false, true, false, false);
        checkStr("tr''", "", false, false, true, false, true);
        checkStr("tr's'", "s", false, false, true, false, true);
        checkStr("rt''", "", false, false, true, false, true);
        checkStr("rt's'", "s", false, false, true, false, true);
        checkStr("TR''", "", false, false, true, false, true);
        checkStr("RT''", "", false, false, true, false, true);

        // f-strings still work on 3.14 and are mutually exclusive with t-strings
        checkStr("f''", "", false, true, false, false, false);
        checkStr("f's'", "s", false, true, false, false, false);
        checkStr("fr''", "", false, true, false, false, true);
        checkStr("rf''", "", false, true, false, false, true);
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
