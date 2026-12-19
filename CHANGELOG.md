# Notes de version

## [0.4.0](https://github.com/Les-Chauffagistes/chauffassistant/compare/v0.3.0...v0.4.0) (2026-12-19)


### Fonctionnalités

* **ui:** redesign dashboard, thermostats and settings with searchabl… ([be6d625](https://github.com/Les-Chauffagistes/chauffassistant/commit/be6d625e31f0656be97a7cec0e777516d0de7df2))
* **ui:** redesign dashboard, thermostats and settings with searchable illustrated guides ([b3f5658](https://github.com/Les-Chauffagistes/chauffassistant/commit/b3f5658cc71e4a829149ed2e46c52dd180956c11))

## [0.3.0](https://github.com/Les-Chauffagistes/chauffassistant/compare/v0.2.0...v0.3.0) (2026-12-09)


### Fonctionnalités

* add Zigbee MQTT sharing and local HTTPS ([ec03502](https://github.com/Les-Chauffagistes/chauffassistant/commit/ec03502df670fb438a11a037b878f48e00ad09bc))
* improve mobile experience and heating controls ([5ed7fa8](https://github.com/Les-Chauffagistes/chauffassistant/commit/5ed7fa858d2d1e351026a00d3fc5f683fc952bdf))
* improve smartphone usability and update user guides ([f261268](https://github.com/Les-Chauffagistes/chauffassistant/commit/f26126895221a3bc4ba70ac2c56ada1a4b9b429a))
* publish ChauffAssistant local server ([d3b100c](https://github.com/Les-Chauffagistes/chauffassistant/commit/d3b100cc04d118db6e9d9489521c986e3d6fb70d))


### Corrections

* **ci:** align browser tests with branding and update flow ([cdce923](https://github.com/Les-Chauffagistes/chauffassistant/commit/cdce9233708e3b10379af3c23c5ea163f1d38fc1))
* **ci:** apply installer version floor only at publication ([3cf52c7](https://github.com/Les-Chauffagistes/chauffassistant/commit/3cf52c70c71e1dcc8c89b21bbfdbd40361668a17))
* **ci:** compile installer Python inside Ubuntu 22.04 ([3604da4](https://github.com/Les-Chauffagistes/chauffassistant/commit/3604da4b918613818d88bb001dd294a59f2e7ddc))
* use the release version for its first installer build ([e353506](https://github.com/Les-Chauffagistes/chauffassistant/commit/e353506d5040812b886bfc87179f069eca4051f7))
* use the release version for its first installer build ([2e01b10](https://github.com/Les-Chauffagistes/chauffassistant/commit/2e01b101f20a012ffa02904714509749de052336))


### Documentation

* draft 0.3.0 release notes ([3eafa68](https://github.com/Les-Chauffagistes/chauffassistant/commit/3eafa6893c23c52eee7518525c07cda437185b80))


### CI/CD

* notify website after installer publication ([d8c28c2](https://github.com/Les-Chauffagistes/chauffassistant/commit/d8c28c24eea20e59ddbf7c7f454e099ff920be1f))
* restore Docker workspace ownership on the runner ([ae31984](https://github.com/Les-Chauffagistes/chauffassistant/commit/ae3198451c70f7c817f2110780421ef8287670b4))
* validate PR commit subjects before merging ([5d8a29e](https://github.com/Les-Chauffagistes/chauffassistant/commit/5d8a29edcfbb4382d34d7f9b400b43b37be869e7))
* validate PR commit subjects before merging ([80537e7](https://github.com/Les-Chauffagistes/chauffassistant/commit/80537e7e0b87e310f3b23343b0ed12fb85f592d3))

## 0.3.0 — à paraître

- **Interface smartphone** — La navigation reste accessible en bas de l’écran. Les catégories de réglages ouvrent directement leur formulaire. Les courbes et tableaux d’historique se parcourent au doigt.
- **Thermostat** — Les mineurs configurés avec des paliers peuvent passer directement au niveau adapté au besoin de chauffage, à la hausse comme à la baisse. Le délai minimum entre changements reste en vigueur.
- **Presets BOSminer** — Vous pouvez créer, importer et modifier des presets pendant que le thermostat pilote le mineur. Modifier le preset utilisé par un mineur en fonctionnement redémarre BOSminer pour appliquer les changements. Vous pouvez aussi supprimer un preset inutilisé que le thermostat ne référence pas.
- **Capteurs Zigbee** — ChauffAssistant relance le pont si le dongle USB se déconnecte ou si le pont cesse de répondre. Le délai de sécurité sans nouvelle mesure est configurable et reste fixé à 15 minutes par défaut.
- **Avalon Nano 3S** — Le tableau de bord privilégie le hashrate instantané lorsqu’il est disponible.
- **Documentation** — Le guide intégré et le README décrivent les nouveaux parcours sur smartphone ainsi que le comportement du thermostat et des capteurs.
