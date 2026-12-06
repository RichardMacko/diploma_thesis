"""Interruption-safety mutation testing.

Operators live in :mod:`asr.mutation.operators` and register themselves with
:func:`register`; adding an operator means adding one class. The engine applies each mutant
to a working copy, runs the selected tests through an executor and restores the file.
"""
from asr.mutation.engine import MutantResult, MutationEngine, summarize
from asr.mutation.operators import OPERATORS, Mutant, Operator, generate_mutants, register
from asr.mutation.scope import changed_functions

__all__ = ["MutantResult", "MutationEngine", "summarize", "OPERATORS", "Mutant", "Operator",
           "generate_mutants", "register", "changed_functions"]
