# Contributing

Thank you for looking. funground-circuits is part of the funground projects and follows their rules.

- **Every number comes from the solver.** A change that shows a learner a number, a glow or a warning must take it
  from a solved `Result`, never from a rule about the picture.
- **Models carry their sources.** A new part or a changed number names where it comes from (a datasheet, a standard
  equation) and says its `fidelity` and `assumptions` honestly. See [Adding a part](docs/developer/Adding_a_part.md).
- **Pure Python in the package.** Only `bench.py` may import funground; only `ngspice.py` may run a program. The rest
  must run unchanged in Pyodide.
- **Tests first, tolerances fixed.** Run the whole suite before a pull request ([Testing](docs/developer/Testing.md)).
  Do not loosen a tolerance to make a test pass; find out why it fails.
- **Learner text** is plain English, short sentences, British spelling in prose, American spelling in API names
  (`color=`). Examples are original.
- Work on a branch; changes reach `main` by pull request. Decisions about public names, dependencies and releases are
  the maintainer's.
