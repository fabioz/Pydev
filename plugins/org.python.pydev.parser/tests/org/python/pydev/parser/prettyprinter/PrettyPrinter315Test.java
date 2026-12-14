package org.python.pydev.parser.prettyprinter;

import org.python.pydev.core.IGrammarVersionProvider;

/**
 * Pretty-printer coverage for PEP 798 unpacking in comprehensions (Python 3.15).
 */
public class PrettyPrinter315Test extends AbstractPrettyPrinterTestBase {

    public static void main(String[] args) {
        try {
            DEBUG = true;
            PrettyPrinter315Test test = new PrettyPrinter315Test();
            test.setUp();
            test.tearDown();
            System.out.println("Finished");
            junit.textui.TestRunner.run(PrettyPrinter315Test.class);
        } catch (Throwable e) {
            e.printStackTrace();
        }
    }

    @Override
    protected void setUp() throws Exception {
        super.setUp();
        setDefaultVersion(IGrammarVersionProvider.GRAMMAR_PYTHON_VERSION_3_15);
    }

    public void testStarredListComp() {
        String s = "[*L for L in lists]\n";
        checkPrettyPrintEqual(s);
    }

    public void testStarredSetComp() {
        String s = "{*s for s in sets}\n";
        checkPrettyPrintEqual(s);
    }

    public void testStarredGeneratorExp() {
        String s = "(*it for it in its)\n";
        checkPrettyPrintEqual(s);
    }

    public void testDoubleStarredDictComp() {
        String s = "{**d for d in dicts}\n";
        checkPrettyPrintEqual(s);
    }

    public void testStarredListCompNestedAndIf() {
        String s = "[*L for group in groups if group for L in group]\n";
        checkPrettyPrintEqual(s);
    }

    public void testStarredGenExpAsSoleCallArg() {
        String s = "f(*x for x in it)\n";
        checkPrettyPrintEqual(s);
    }

    public void testNonTopLevelStarIsNotUnpackingComp() {
        String s = "[f(*L) for L in lists]\n";
        checkPrettyPrintEqual(s);
    }

    public void testParenthesizedStarTupleInListComp() {
        String s = "[(*L,) for L in lists]\n";
        checkPrettyPrintEqual(s);
    }

    public void testStarredListCompAssigned() {
        String s = "x = [*L for L in lists]\n";
        checkPrettyPrintEqual(s);
    }

    public void testDoubleStarredDictCompAssigned() {
        String s = "x = {**d for d in dicts}\n";
        checkPrettyPrintEqual(s);
    }

    // --- PEP 810: lazy import syntax ---

    public void testLazyImport() {
        String s = "lazy import json\n";
        checkPrettyPrintEqual(s);
    }

    public void testLazyImportFrom() {
        String s = "lazy from pathlib import Path\n";
        checkPrettyPrintEqual(s);
    }

    public void testLazyImportAs() {
        String s = "lazy import json as j\n";
        checkPrettyPrintEqual(s);
    }

    public void testLazyImportFromAs() {
        String s = "lazy from pathlib import Path as P\n";
        checkPrettyPrintEqual(s);
    }

    public void testLazyImportMultiple() {
        // Without specials the printer emits commas with no trailing space (same as eager imports).
        String s = "lazy import json,os\n";
        checkPrettyPrintEqual(s);
    }

    public void testLazyImportFromMultiple() {
        String s = "lazy from pathlib import Path,PurePath\n";
        checkPrettyPrintEqual(s);
    }

    public void testEagerImportUnchanged() {
        String s = "import json\nfrom pathlib import Path\n";
        checkPrettyPrintEqual(s);
    }

    public void testLazyAsIdentifier() {
        String s = "lazy = 1\n";
        checkPrettyPrintEqual(s);
    }
}
