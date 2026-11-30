## Infer a layer map

2. Otherwise read the repo tree at the base ref (`git ls-tree -r --name-only <BASE>` and the imports in the files there), never the branch head.
   - [Why] A branch that adds an import must not be able to redraw the layers that judge it.

3. List the layers from outermost to innermost, as path globs. A layer may import itself and any layer after it, never one before it.

4. Write the map in CWD, never under `/tmp`, as `layers_inferred_<timestamp>.yaml`, with a plain Write:

```yaml
source: inferred, not declared
layers:
  - name: infra
    paths: ["infra/**"]
  - name: domain
    paths: ["domain/**"]
```

5. Pass that file to `--layers`.
   - [Instruction] When the inferred map holds fewer than 2 layers, skip `--layers` and report dependency direction as "not checked (inferred map has <2 layers)".
   - [Why] A single layer has no direction to violate, so its clean result is misleading.

6. Link the saved file in your report, labelled "inferred, not declared".
