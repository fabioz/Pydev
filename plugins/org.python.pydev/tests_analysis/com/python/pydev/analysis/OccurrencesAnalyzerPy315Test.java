package com.python.pydev.analysis;

import org.eclipse.jface.text.Document;
import org.python.pydev.ast.analysis.messages.IMessage;
import org.python.pydev.core.IPythonNature;
import org.python.pydev.parser.jython.ParseException;

/**
 * Analysis tests for PEP 798 unpacking in comprehensions (Python 3.15).
 */
public class OccurrencesAnalyzerPy315Test extends AnalysisTestsBase {

    public static void main(String[] args) {
        try {
            OccurrencesAnalyzerPy315Test analyzer2 = new OccurrencesAnalyzerPy315Test();
            analyzer2.setUp();
            analyzer2.testStarredListCompScope();
            analyzer2.tearDown();
            System.out.println("finished");
            junit.textui.TestRunner.run(OccurrencesAnalyzerPy315Test.class);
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
        GRAMMAR_TO_USE_FOR_PARSING = IPythonNature.GRAMMAR_PYTHON_VERSION_3_15;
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

    public void testStarredListCompScope() {
        doc = new Document("""
                lists = [[1, 2], [3]]
                print([*L for L in lists])
                """);
        checkNoError();
    }

    public void testStarredSetCompScope() {
        doc = new Document("""
                sets = [{1}, {2, 3}]
                print({*s for s in sets})
                """);
        checkNoError();
    }

    public void testDoubleStarredDictCompScope() {
        doc = new Document("""
                dicts = [{'a': 1}, {'b': 2}]
                print({**d for d in dicts})
                """);
        checkNoError();
    }

    public void testStarredGeneratorExpScope() {
        doc = new Document("""
                its = [[1], [2, 3]]
                print(list((*it for it in its)))
                """);
        checkNoError();
    }

    public void testStarredCompUndefinedIterable() {
        doc = new Document("""
                print([*L for L in missing_lists])
                """);
        IMessage[] messages = checkError("Undefined variable: missing_lists\n");
        assertEquals(1, messages.length);
    }

    public void testDoubleStarredDictCompUndefinedIterable() {
        doc = new Document("""
                print({**d for d in missing_dicts})
                """);
        IMessage[] messages = checkError("Undefined variable: missing_dicts\n");
        assertEquals(1, messages.length);
    }

    public void testStarredCompTargetUsedInStarredExpr() {
        doc = new Document("""
                def flatten(lists):
                    return [*L for L in lists]
                """);
        checkNoError();
    }

    public void testDoubleStarredDictCompKeyFromTarget() {
        doc = new Document("""
                def merge(dicts):
                    return {**d for d in dicts}
                """);
        checkNoError();
    }

    public void testStarredGenExpAsSoleCallArgScope() {
        doc = new Document("""
                def f(*args):
                    pass
                it = [[1], [2]]
                f(*x for x in it)
                """);
        checkNoError();
    }

    // --- PEP 810: lazy import syntax (bindings treated like normal imports) ---

    public void testLazyImportBindsName() {
        doc = new Document("""
                lazy import sys
                print(sys)
                """);
        checkNoError();
    }

    public void testLazyImportFromBindsName() {
        doc = new Document("""
                lazy from sys import path
                print(path)
                """);
        checkNoError();
    }

    public void testLazyImportAsBindsAlias() {
        doc = new Document("""
                lazy import sys as system
                print(system)
                """);
        checkNoError();
    }
}
