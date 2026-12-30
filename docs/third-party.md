# Third-party software and attribution

The demo replays captured research results. Fresh analysis requires authorised source checkouts. The upstream links below identify the revisions used and may require sign-in.

| Project | Role and version | Licence information |
| --- | --- | --- |
| [Moodle](https://github.com/moodle/moodle/tree/2df605b1e093248e8f8d1e2fc081fb3b1f65665f) | The Moodle project supplies the 5.2.4 learning platform, assignment APIs and web services. The [demo image](../docker/moodle/Dockerfile) downloads Moodle and installs its Composer dependencies. | Moodle core uses [GNU GPL v3 or later](https://moodledev.io/general/license). See the [upstream licence text](https://github.com/moodle/moodle/blob/2df605b1e093248e8f8d1e2fc081fb3b1f65665f/COPYING.txt). |
| [MQ-EdTech Majordomo](https://github.com/MQ-EdTech/majordomo/tree/8ab12c4a1ac1d3c23e861f5ca9951e6cd3848115) | The analysis engine produces the rule outcomes and metrics. The recorded engine version is 4.5.17 from `engine/VERSION`. The package metadata reports 4.2.0. | No project-wide licence was found at the pinned revision. Confirm access and redistribution rights with the maintainers. The embedded Zita licence covers Zita. |
| [MQ-EdTech Zita](https://github.com/MQ-EdTech/Zita/tree/0f479da2b43830195d4d4ae4a805f75e48e636c9) | The Processing analyser at v4.2.5 is built from source in the [optional analysis profile](../docker/analysis/run.sh). | [MIT licence](https://github.com/MQ-EdTech/Zita/blob/0f479da2b43830195d4d4ae4a805f75e48e636c9/LICENSE), copyright 2024 Adam Fulton. Preserve the upstream notice when distributing copies or substantial portions. |
| [PyYAML](https://github.com/yaml/pyyaml) | Runtime YAML parser (`PyYAML>=6.0,<7`) declared in [worker requirements](../worker/requirements.txt) for pipeline and adapter-contract validation. | [MIT licence](https://github.com/yaml/pyyaml/blob/main/LICENSE). Preserve the upstream copyright and permission notice when redistributing. |

## Runtime and build tools

The [Compose configuration](../compose.yaml) runs [PostgreSQL](https://www.postgresql.org/about/licence/) and [PHP](https://www.php.net/license/) with Apache. The [analysis image](../docker/analysis/Dockerfile) uses [Python](https://docs.python.org/3/license.html), [Eclipse Temurin](https://adoptium.net/temurin/) and [Apache Maven](https://maven.apache.org/license.html). Consult the specific distributions and bundled notices before redistributing images or dependencies.

## Repository licence status

This repository has no declared project-wide licence. Citation identifies the work and does not grant reuse rights. Before licensing or redistributing the plugin, research code or captured outputs, confirm ownership, any institutional terms and the applicable upstream requirements for each. The [evidence inventory](evidence.md) distinguishes captured outputs from generated reports. No third-party endorsement is implied.
