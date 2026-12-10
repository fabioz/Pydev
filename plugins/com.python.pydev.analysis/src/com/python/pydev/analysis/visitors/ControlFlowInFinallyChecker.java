/**
 * Copyright (c) 2026 by Appcelerator, Inc. and others. All Rights Reserved.
 * Licensed under the terms of the Eclipse Public License (EPL).
 * Please see the license.txt included with this distribution for details.
 * Any modifications to this file must keep this entire header intact.
 */
package com.python.pydev.analysis.visitors;

import org.python.pydev.ast.codecompletion.revisited.visitors.AbstractVisitor;
import org.python.pydev.ast.codecompletion.revisited.modules.SourceToken;
import org.python.pydev.core.IAnalysisPreferences;
import org.python.pydev.parser.jython.SimpleNode;
import org.python.pydev.parser.jython.ast.Break;
import org.python.pydev.parser.jython.ast.Continue;
import org.python.pydev.parser.jython.ast.Return;
import org.python.pydev.shared_core.structure.FastStack;

/**
 * PEP 765 / CPython 3.14: warn when {@code return}/{@code break}/{@code continue}
 * leave a {@code finally} block. Stack rules mirror CPython {@code ast_preprocess.c}.
 */
public final class ControlFlowInFinallyChecker {

    private static final class Context {
        final boolean inFinally;
        final boolean inFuncdef;
        final boolean inLoop;

        Context(boolean inFinally, boolean inFuncdef, boolean inLoop) {
            this.inFinally = inFinally;
            this.inFuncdef = inFuncdef;
            this.inLoop = inLoop;
        }
    }

    private final FastStack<Context> stack = new FastStack<Context>(8);
    private final OccurrencesVisitor visitor;

    public ControlFlowInFinallyChecker(OccurrencesVisitor visitor) {
        this.visitor = visitor;
    }

    public void beforeFinally() {
        stack.push(new Context(true, false, false));
    }

    public void afterFinally() {
        stack.pop();
    }

    public void beforeFunctionDef() {
        stack.push(new Context(false, true, false));
    }

    public void afterFunctionDef() {
        stack.pop();
    }

    public void beforeLoop() {
        stack.push(new Context(false, false, true));
    }

    public void afterLoop() {
        stack.pop();
    }

    public void visitReturn(Return node) {
        // Walk past loop frames: return always leaves the function, so a loop
        // inside finally must not hide an enclosing finally (PEP 765 intent;
        // same bug as CPython ast_preprocess.c / gh-162575). Stop at a nested
        // function frame (return stays in that function).
        for (int i = stack.size() - 1; i >= 0; i--) {
            Context ctx = stack.get(i);
            if (ctx.inFuncdef) {
                return;
            }
            if (ctx.inFinally) {
                addWarning(node, "'return' in a 'finally' block");
                return;
            }
            // else: loop frame — keep walking
        }
    }

    public void visitBreak(Break node) {
        checkLoopExit(node, "'break' in a 'finally' block");
    }

    public void visitContinue(Continue node) {
        checkLoopExit(node, "'continue' in a 'finally' block");
    }

    private void checkLoopExit(SimpleNode node, String message) {
        if (!stack.empty()) {
            Context ctx = stack.peek();
            if (ctx.inFinally && !ctx.inLoop) {
                addWarning(node, message);
            }
        }
    }

    private void addWarning(SimpleNode node, String message) {
        SourceToken token = AbstractVisitor.makeToken(node, visitor.moduleName, visitor.nature, visitor.current);
        visitor.messagesManager.addMessage(IAnalysisPreferences.TYPE_CONTROL_FLOW_IN_FINALLY, token, message);
    }
}
