# ADR 0002: Help is on by default and measurable

Date: 2026-12-24
Status: accepted

## Context

In its first full game a 4B model had lethal damage and aimed its burn at a creature. Arithmetic and routine habits were losing games before judgement mattered.

## Decision

The engine works out combat and burn math, and a short list of guardrails removes moves that are nearly always wrong. Both are on by default. `--plain` turns them off, and `--compare` plays every round both ways.

## Consequences

Games are closer and more fun to watch. The risk is that the help plays the game, so each new guardrail needs a spec, a line in the README, and a comparison before anyone claims it works.
