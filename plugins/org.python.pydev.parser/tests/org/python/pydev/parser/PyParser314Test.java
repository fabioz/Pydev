package org.python.pydev.parser;

import org.python.pydev.core.IGrammarVersionProvider;
import org.python.pydev.core.IPythonNature;
import org.python.pydev.core.IPythonNature.Versions;
import org.python.pydev.parser.grammar314.PythonGrammar314;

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
}
