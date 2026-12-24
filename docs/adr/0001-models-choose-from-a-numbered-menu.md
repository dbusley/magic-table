# ADR 0001: Models choose from a numbered menu

Date: 2026-12-24
Status: accepted

## Context

Claude agents drive a seat with typed commands. Small local models cannot: they invent cards, misspell names, and act on boards that have moved on.

## Decision

`play.py` lists the legal choices with numbers and accepts only numbers, with a reason and a plan. Unusable answers get two more tries, then a safe legal move that is counted in the summary.

## Consequences

Illegal play stops being a problem, so what is left is judgement. The menu becomes part of the product: a missing or misleading choice looks like bad play. Numbering starts at 1, because a 4B model kept answering 1 when the only choice was 0.
