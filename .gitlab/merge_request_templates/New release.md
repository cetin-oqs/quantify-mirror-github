## Checklist for a new release

1. [ ] Review that `AUTHORS.md` has been updated.
2. [ ] Review `@deprecated` and `FutureWarnings` that can be cleaned up now.

3. CI pipeline:
   - [ ] Automated pipeline passes.
   - [ ] All tests pass.
   - [ ] Manual tests: Pytest (both macOS and Windows) run locally and passed.

4. [ ] Create tag for bumped version (CalVer vYY.WW.MICRO):
   - Merge this MR into `main`.
   - Switch to `main` branch.
   - Create and push an **annotated** tag `vYY.WW.MICRO` pointing to the merge commit:

      ```bash
      echo $NEW_VERSION

      git tag -a "v${NEW_VERSION}"  # Note: should be vYY.WW.MICRO, not YY.WW.MICRO
      # You will be prompted for a tag description: `Release vYY.WW.MICRO`
      git push origin "v${NEW_VERSION}"
      ```

5. When `release-testpypi` job of the tag pipeline succeeds:
   - [ ] Install package in (test) env and validate (e.g., run a quick notebook).

       ```bash
       pip install quantify==x.x.x --extra-index-url=https://test.pypi.org/simple/
       ```

     - _(For creating test env)_

         ```bash
         ENV_NAME=qtest # Adjust
         PY_VER=3.11
         DISPLAY_NAME="Python $PY_VER Quantify Test Env" && echo $DISPLAY_NAME # Adjust

         conda create --name $ENV_NAME python=$PY_VER
         conda activate $ENV_NAME
         conda install -c conda-forge jupyterlab
         python -m ipykernel install --user --name=$ENV_NAME --display-name="$DISPLAY_NAME"
         ```

6. [ ] Release on PyPi by triggering manual `release-pypi` job and wait till it succeeds.
7. [ ] Review and merge the `chore(changelog)` merge request that the tag pipeline opens after `release-pypi`.
8. [ ] Inform the Quantify Marketing Team.
