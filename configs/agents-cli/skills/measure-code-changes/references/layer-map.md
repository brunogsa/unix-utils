## Infer a layer map

2. Otherwise read the repo tree at the base ref (`git ls-tree -r --name-only <BASE>` and the imports in the files there), never the branch head.
   - [Why] A branch that adds an import could otherwise redefine the layers used to check it.

3. List the layers from outermost to innermost, as path globs. A layer may import itself and any layer after it, never one before it.

4. Write `layers_inferred.yaml` in the shared run directory:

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
   - [Why] A single layer has no dependency direction to check, so a pass would mislead the reader.

6. Link the saved file in your report, labelled "inferred, not declared".
