#!/usr/bin/env python3

import argparse
import os

import libct.explore

# Our main program starts now!
f = argparse.RawTextHelpFormatter._split_lines


def _split_lines(self, text: str, width: int) -> list:
    return f(self, text, width) + [""]


argparse.RawTextHelpFormatter._split_lines = _split_lines
parser = argparse.ArgumentParser(formatter_class=argparse.RawTextHelpFormatter)

# positional arguments
parser.add_argument(
    "modpath",
    metavar="path.to.module",
    help="""
    import path to the target module (file) relative to the project root
    Ex1: ./a/b/c.py -> a.b.c
    Ex2: ./def.py -> def
    """,
)
parser.add_argument(
    "input",
    metavar="input_dict",
    help="""
    dictionary of initial arguments to be passed into the target function
    Please note that the double quotes enclosing the dictionary cannot be omitted!
    Ex1: func(a=1,b=2) -> \"{'a':1,'b':2}\"
    Ex2: func(a='',b='') -> \"{'a':'','b':''}\"

    If a function parameter is not assigned in this dictionary, the program will first
    check if it has a type annotation. If it does, the program will use the corresponding
    constructor as its default value. For example, int() returns 0 and str() returns an
    empty string. Otherwise the program continues to check if it provides a default value.
    If it does, the default value will be used directly. Otherwise the program simply uses
    an empty string as its default value.
    """,
)

# optional arguments
parser.add_argument(
    "--dump_projstats",
    dest="dump_projstats",
    action="store_true",
    help="""
    dump project statistics under the directory
    "./project_statistics/{ProjectName}/{path.to.module}/{FUNC}/"
    """,
)
parser.add_argument(
    "--file_as_total",
    dest="file_as_total",
    action="store_true",
    help="""
    By default the program stops testing when the full coverage of this
    target function is achieved. If this option is enabled, the program stops testing
    when the full coverage of this target "file" is achieved instead.
    """,
    default=False,
)
parser.add_argument(
    "-d",
    "--formula",
    dest="formula",
    help="""
    name of directory or file to store smtlib2 formulas
    - When this argument is a pure positive integer N, it means that we only want to
      store the N_th constraint where N is the number "SMT-id" shown in the log. The file
      should be named {N}.smt2 in the current directory.
    - Otherwise, this argument names the directory, and all constraints will be stored
      in this directory whose names follow the rule mentioned above.
      In either case, these *.smt2 files should be able to be called by a solver directly.
    """,
    default=None,
)
parser.add_argument(
    "-s",
    "--func",
    dest="func",
    help="""
    name of the target function
    - If the function {f} is standalone, this name is {f}.
    - If the function {f} belongs to a class {C}, this name should be {C.f}.
    - If the function name is the same as that of the target file, this option can be omitted.
    """,
    default=None,
)
parser.add_argument(
    "--include_exception",
    dest="include_exception",
    action="store_true",
    help="also update coverage statistics when the iteration is terminated by a exception.",
)
parser.add_argument(
    "-m",
    "--iter",
    dest="iter",
    help="maximum number of iterations [default = oo]",
    type=int,
    default=0,
)
parser.add_argument(
    "--lib",
    dest="lib",
    help="""
    another library path to be inserted at the beginning of sys.path
    For example, if the target function resides in another folder requiring a virtual environment,
    you may want to do "--lib {path-to-target-root}/.venv/lib/python3.8/site-packages".
    """,
    default=None,
)
parser.add_argument(
    "-l",
    "--logfile",
    dest="logfile",
    help="""
    path to the desired log file
    - When this argument is an empty string, all logging messages will not be dumped either to
      screens or to files.
    - When this option is not set, the logging messages will be dumped to screens.
    """,
    default=None,
)
parser.add_argument(
    "-r",
    "--root",
    dest="root",
    help="""
    path to the project root which the target function resides in  [default = path/to/this/project]
    The option should always be provided if the target function resides in another folder.
    """,
    default=os.path.dirname(__file__),
)
parser.add_argument(
    "--safety",
    dest="safety",
    help="""
    indicates the behavior when the values in Python and in SMTLIB2 of
    a concolic object are not equal. [default = 0]

    0 The symbolic expression is still preserved even if the values are different. (default)
    1 The symbolic expression is erased when values are different, but the program still continues.
    2 The symbolic expression is erased when values are different, and the program terminates soon.

    Only in level 0 don't we verify the return value of the target function since some objects
    in fact are not picklable, and therefore the return value is not printed in the end.
    """,
    type=int,
    default=0,
)
parser.add_argument(
    "--single_timeout",
    dest="single_timeout",
    help="timeout (sec.) for the tester to go through one iteration [default = 15]",
    type=int,
    default=15,
)
parser.add_argument(
    "-t",
    "--timeout",
    dest="timeout",
    help="timeout (sec.) for the solver to solve a constraint [default = 10]",
    type=int,
    default=10,
)
parser.add_argument(
    "--total_timeout",
    dest="total_timeout",
    help="timeout (sec.) for the tester to go through all iterations [default = 900]",
    type=int,
    default=900,
)
parser.add_argument(
    "-v",
    "--verbose",
    dest="verbose",
    help="""
    logging level [default = 1]

    0 Show messages whose levels not lower than WARNING.
    1 Show messages from (0), plus basic iteration information. (default)
    2 Show messages from (1), plus solver information.
    3 Show messages from (2), plus all concolic objects' information.
    """,
    type=int,
    default=1,
)

# Solver configuration
# solver = [z3seq, z3str, trauc, cvc4]
# parser.add_argument(
#     "--solver",
#     dest="solver",
#     help="solver type [default = cvc4]\nWe currently only support CVC4.",
#     default="cvc4",
# )

# Parse arguments
args = parser.parse_args()
funcname = t if (t := args.func) else args.modpath.split(".")[-1]
statsdir = (
    os.path.abspath(os.path.dirname(__file__))
    + "/project_statistics/"
    + os.path.abspath(args.root).split("/")[-1]
    + "/"
    + args.modpath
    + "/"
    + funcname
    if args.dump_projstats
    else None
)
engine = libct.explore.ExplorationEngine(
    solver="cvc5",
    timeout=args.timeout,
    safety=args.safety,
    store=args.formula,
    verbose=args.verbose,
    logfile=args.logfile,
    statsdir=statsdir,
)
print(eval(args.input))
print(
    "\nTotal iterations:",
    engine.explore(
        args.modpath,
        eval(args.input),
        root=args.root,
        funcname=args.func,
        max_iterations=args.iter,
        single_timeout=args.single_timeout,
        total_timeout=args.total_timeout,
        deadcode=set(),
        include_exception=args.include_exception,
        lib=args.lib,
        file_as_total=args.file_as_total,
    )[0],
)
##############################################################################

################################################################
# This section prints the generated inputs and coverage results.
# print("\nGenerated inputs")
# print(engine.inputs)
# if len(engine.errors) > 0: print("\nError inputs"); print(engine.errors)
# engine.print_coverage() # Line coverage + Missing lines
# if result_list := list(zip(engine.inputs, engine.results)):
#     print("# of input vectors:", len(result_list)); print(result_list); print()
################################################################
