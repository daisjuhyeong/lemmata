# Vendored libraries

- **Cytoscape.js 3.34.4** (`cytoscape.min.js`), MIT licence (`LICENSE`).
  Source: npm registry tarball https://registry.npmjs.org/cytoscape/-/cytoscape-3.34.4.tgz , file `package/dist/cytoscape.min.js`.
  Tarball sha256: `0d02363d99d805ce8d91fdecab7b2a8cb91ee280d67f309ce44c161d117b4679`.
  Project: https://js.cytoscape.org/

- **three.js 0.187.0** (`three-garden.min.js`), MIT licence (`LICENSE-three`). Used by the research garden (S44, `hub/garden3d.js`; S68 sunken pots and watering can, `hub/garden-roots.js`).
  Source: npm registry tarball https://registry.npmjs.org/three/-/three-0.187.0.tgz , file `package/build/three.module.js`,
  bundled with esbuild 0.24.0 to the classes `garden3d.js`, `garden-roots.js` and `pot3d.js` use (`export { … } from 'three.module.js'`, `--bundle --minify --format=esm`).
  Tarball sha256: `ff540832ded0cfe919764d24a3d88f3e2a05f23303f876423e4f893841e90728`. To rebuild after using another class: list the `THREE.*` names in garden3d.js and bundle again.
  Project: https://threejs.org/
