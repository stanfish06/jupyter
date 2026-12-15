# jlab

A `jlab` command that opens a preconfigured JupyterLab in any directory and runs notebook kernels in that project's uv environment. It comes with vim keys, a git panel, basedpyright type checking, and ruff formatting on save.

<table width="100%">
  <tr>
    <th>basedpyright diagnostics and ruff-formatted cells, running in the project's kernel</th>
  </tr>
  <tr>
    <td width="100%">
      <img src="./assets/demo.png" width="800" />
    </td>
  </tr>
</table>

---

### Installation

Requires [uv](https://docs.astral.sh/uv/getting-started/installation/) on Linux, macOS or Windows.

```bash
uv tool install git+https://github.com/stanfish06/jupyter
```

Then run it from any project:

```bash
cd ~/my-project
jlab
```

Upgrade with `uv tool upgrade jlab`. See [Usage](./docs/usage.md) for how jlab picks the kernel, where settings live, and known limitations.

### Development

- [Working on jlab](./docs/development/README.md)
