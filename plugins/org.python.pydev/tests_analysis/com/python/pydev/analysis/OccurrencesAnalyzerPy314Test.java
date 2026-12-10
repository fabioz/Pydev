package com.python.pydev.analysis;

import org.eclipse.jface.text.Document;
import org.python.pydev.ast.analysis.messages.IMessage;
import org.python.pydev.core.IPythonNature;
import org.python.pydev.parser.jython.ParseException;

/**
 * Analysis tests for PEP 765: control flow that leaves a {@code finally} block
 * (CPython 3.14 {@code SyntaxWarning} behavior). The diagnostic is applied for
 * any grammar/project version.
 */
public class OccurrencesAnalyzerPy314Test extends AnalysisTestsBase {

    public static void main(String[] args) {
        try {
            OccurrencesAnalyzerPy314Test analyzer2 = new OccurrencesAnalyzerPy314Test();
            analyzer2.setUp();
            analyzer2.testReturnInFinallyWarns();
            analyzer2.tearDown();
            System.out.println("finished");
            junit.textui.TestRunner.run(OccurrencesAnalyzerPy314Test.class);
            System.out.println("finished all");
        } catch (Throwable e) {
            e.printStackTrace();
        }
        System.exit(0);
    }

    private int initialGrammar;

    @Override
    public void setUp() throws Exception {
        initialGrammar = GRAMMAR_TO_USE_FOR_PARSING;
        GRAMMAR_TO_USE_FOR_PARSING = IPythonNature.GRAMMAR_PYTHON_VERSION_3_14;
        super.setUp();
    }

    @Override
    public void tearDown() throws Exception {
        GRAMMAR_TO_USE_FOR_PARSING = initialGrammar;
        ParseException.verboseExceptions = true;
        super.tearDown();
    }

    @Override
    protected boolean isPython3Test() {
        return true;
    }

    public void testReturnInFinallyWarns() {
        doc = new Document("""
                def f():
                    try:
                        pass
                    finally:
                        return 42
                """);
        IMessage[] messages = checkError("'return' in a 'finally' block\n");
        assertEquals(1, messages.length);
        assertEquals(5, messages[0].getStartLine(doc));
    }

    public void testBreakInFinallyWarns() {
        doc = new Document("""
                for x in range(10):
                    try:
                        pass
                    finally:
                        break
                """);
        IMessage[] messages = checkError("'break' in a 'finally' block\n");
        assertEquals(1, messages.length);
        assertEquals(5, messages[0].getStartLine(doc));
    }

    public void testContinueInFinallyWarns() {
        doc = new Document("""
                for x in range(10):
                    try:
                        pass
                    finally:
                        continue
                """);
        IMessage[] messages = checkError("'continue' in a 'finally' block\n");
        assertEquals(1, messages.length);
        assertEquals(5, messages[0].getStartLine(doc));
    }

    public void testReturnInNestedTryInsideFinallyWarns() {
        doc = new Document("""
                def f():
                    try:
                        pass
                    finally:
                        try:
                            return 42
                        except:
                            pass
                """);
        IMessage[] messages = checkError("'return' in a 'finally' block\n");
        assertEquals(1, messages.length);
        assertEquals(6, messages[0].getStartLine(doc));
    }

    public void testReturnInNestedFunctionInFinallyNoWarn() {
        doc = new Document("""
                try:
                    pass
                finally:
                    def f():
                        return 42
                """);
        checkNoError();
    }

    public void testReturnInLoopInsideFinallyWarns() {
        // return leaves the function (and thus the finally) even when nested in a loop
        doc = new Document("""
                def f():
                    try:
                        pass
                    finally:
                        for x in range(10):
                            return x
                """);
        IMessage[] messages = checkError("'return' in a 'finally' block\n");
        assertEquals(1, messages.length);
        assertEquals(6, messages[0].getStartLine(doc));
    }

    public void testReturnInNestedFunctionInLoopInFinallyNoWarn() {
        // stack-walk must stop at nested function frames (not warn past them)
        doc = new Document("""
                try:
                    pass
                finally:
                    for x in range(10):
                        def f():
                            return 42
                """);
        checkNoError();
    }

    public void testBreakInLoopInsideFinallyNoWarn() {
        doc = new Document("""
                try:
                    pass
                finally:
                    for x in range(10):
                        break
                """);
        checkNoError();
    }

    public void testContinueInLoopInsideFinallyNoWarn() {
        doc = new Document("""
                try:
                    pass
                finally:
                    for x in range(10):
                        continue
                """);
        checkNoError();
    }

    public void testWhileBreakInFinallyNoWarn() {
        doc = new Document("""
                try:
                    pass
                finally:
                    while True:
                        break
                """);
        checkNoError();
    }

    public void testReturnInFinallyAlsoWarnsOnOlderGrammar() {
        // PEP 765 analysis applies for any grammar version (not only 3.14).
        int restore = GRAMMAR_TO_USE_FOR_PARSING;
        GRAMMAR_TO_USE_FOR_PARSING = IPythonNature.GRAMMAR_PYTHON_VERSION_3_12;
        try {
            doc = new Document("""
                    def f():
                        try:
                            pass
                        finally:
                            return 42
                    """);
            IMessage[] messages = checkError("'return' in a 'finally' block\n");
            assertEquals(1, messages.length);
        } finally {
            GRAMMAR_TO_USE_FOR_PARSING = restore;
        }
    }

    public void testSyntaxErrorOnTStrings() throws Exception {
        doc = new Document("t'tstring{'");
        IMessage[] messages = checkError("SyntaxError: Empty expression not allowed in f-string, Unbalanced '{'");
        assertEquals(1, messages.length);
        assertEquals(1, messages[0].getStartLine(doc));
        assertEquals(10, messages[0].getStartCol(doc));
        assertEquals(11, messages[0].getEndCol(doc));
    }

    public void testErrorOnTStringsExpression() throws Exception {
        ParseException.verboseExceptions = false;
        doc = new Document("t'tstring{i i i}'");
        IMessage[] messages = checkError("SyntaxError: invalid syntax");
        assertEquals(1, messages.length);
        assertEquals(1, messages[0].getStartLine(doc));
        assertEquals(13, messages[0].getStartCol(doc));
        assertEquals(14, messages[0].getEndCol(doc));
    }

    public void testErrorOnMultiLineTStringsExpression() throws Exception {
        ParseException.verboseExceptions = false;
        doc = new Document("t'''\ntstring{i i i}\n\n'''");
        IMessage[] messages = checkError("SyntaxError: invalid syntax");
        assertEquals(1, messages.length);
        assertEquals(2, messages[0].getStartLine(doc));
        assertEquals(11, messages[0].getStartCol(doc));
        assertEquals(12, messages[0].getEndCol(doc));
    }

    public void testTstringVarNotDeclared() throws Exception {
        ParseException.verboseExceptions = false;
        doc = new Document("t'{{{test}}}'");
        IMessage[] messages = checkError("Undefined variable: test");
        assertEquals(1, messages.length);
        assertEquals(1, messages[0].getStartLine(doc));
        assertEquals(6, messages[0].getStartCol(doc));
        assertEquals(10, messages[0].getEndCol(doc));
    }

    public void testSemanticAnalysisOfTStrings() throws Exception {
        ParseException.verboseExceptions = false;
        doc = new Document("a = 10\nt'{a}'");
        checkNoError();
    }

    public void testSemanticAnalysisOfTStringsUndefined() throws Exception {
        ParseException.verboseExceptions = false;
        doc = new Document("a = 10\nt'{b}'");
        IMessage[] messages = checkError("Undefined variable: b");
        assertEquals(1, messages.length);
        assertEquals(2, messages[0].getStartLine(doc));
        assertEquals(4, messages[0].getStartCol(doc));
        assertEquals(5, messages[0].getEndCol(doc));
    }

    public void testEmptyTString() throws Exception {
        doc = new Document("""
                def fn():
                    if True:
                        return t""
                """);
        checkNoError();
    }

    public void testTStringOkEscapedBraces() throws Exception {
        doc = new Document("""
                def fn():
                    t'{{message}}'
                """);
        checkNoError();
    }

    public void testTStringOkFormatSpec() throws Exception {
        doc = new Document("""
                def fn():
                    var = 10
                    width = 5
                    print(t'{var:>{width}}')
                """);
        checkNoError();
    }

    public void testTStringRawOk() throws Exception {
        doc = new Document("""
                variety = 'cheddar'
                x = tr'Try some {variety} cheese!'
                y = rt'Try some {variety} cheese!'
                """);
        checkNoError();
    }

}
