/**
 * @name Repeated Python string literal
 * @description Use one named constant for a nontrivial string repeated at least three times in a file.
 * @kind problem
 * @problem.severity error
 * @precision high
 * @id py/maintainability/repeated-literal
 * @tags maintainability
 */

import python

private predicate candidate(StringLiteral literal, string value) {
  value = literal.getText() and
  value.length() >= 5 and
  not literal.getLocation().getFile().getBaseName().matches("test%") and
  not exists(ExprStmt stmt | stmt.getValue() = literal) and
  not value.regexpMatch("[_a-zA-Z0-9-]+") and
  not value.regexpMatch("[0-9{} ._%:dfrsymhYMHS<>-]+") and
  not value.regexpMatch("#[0-9a-fA-F]{6}")
}

from StringLiteral literal, string value, int occurrences
where
  candidate(literal, value) and
  occurrences =
    count(StringLiteral other |
      candidate(other, value) and other.getLocation().getFile() = literal.getLocation().getFile()
    ) and
  occurrences >= 3
select literal,
  "Extract a constant for this string used " + occurrences.toString() + " times in this file."
