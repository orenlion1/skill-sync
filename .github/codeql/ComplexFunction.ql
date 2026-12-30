/**
 * @name High cognitive complexity in a Python function
 * @description Simplify functions with more than 15 points of branching and nesting.
 * @kind problem
 * @problem.severity error
 * @precision high
 * @id py/maintainability/complex-function
 * @tags maintainability
 */

import python

/** Count an elif once without treating the previous branches as enclosing blocks. */
private predicate increasesNesting(AstNode outer, AstNode inner) {
  outer.contains(inner) and
  (
    outer instanceof For
    or
    outer instanceof While
    or
    outer instanceof ExceptionHandler
    or
    outer instanceof IfExp
    or
    exists(If branch |
      outer = branch and
      not branch.getElif().contains(inner) and
      not inner = branch.getElif()
    )
  )
}

private predicate hasElse(AstNode node) {
  exists(If branch | node = branch and exists(branch.getOrelse(0)) and not exists(branch.getElif()))
  or
  exists(node.(For).getOrelse(0))
  or
  exists(node.(While).getOrelse(0))
}

/** Follow explicit def statements, excluding synthetic scopes for comprehensions. */
private Function localParent(Function child) {
  exists(FunctionDef defn | defn.getDefinedFunction() = child and result = defn.getScope())
}

/** Nested local functions contribute to the enclosing function as well. */
private int points(Function fn, AstNode node) {
  node instanceof BoolExpr and result = 1
  or
  (
    node instanceof If or
    node instanceof For or
    node instanceof While or
    node instanceof ExceptionHandler or
    node instanceof IfExp
  ) and
  result =
    1 + count(AstNode branch | branch = node and hasElse(branch)) +
      count(AstNode outer |
        not node.(If).isElif() and
        localParent*(outer.getScope().(Function)) = fn and
        (
          increasesNesting(outer, node)
          or
          outer instanceof Function and outer.contains(node)
        )
      )
}

from Function fn, int score
where
  exists(FunctionDef defn | defn.getDefinedFunction() = fn) and
  score = sum(AstNode node | localParent*(node.getScope().(Function)) = fn | points(fn, node)) and
  score > 15
select fn,
  "Reduce the cognitive complexity of this function from " + score.toString() + " to at most 15."
