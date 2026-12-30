# Third-party software and attribution

The production components on `main` target Moodle 5.2+ and Python 3.10+ (tested on 3.14). The table below records direct runtime dependencies and upstream references pinned by the current plugin contract.

| Project | Role and version | Licence information |
| --- | --- | --- |
| [Moodle](https://github.com/moodle/moodle/tree/2df605b1e093248e8f8d1e2fc081fb3b1f65665f) | Reference LMS platform (5.2.4) supplying assignment APIs, File API, locking and REST web services for [`local_revisioningest`](../moodle/local/revisioningest/). | Moodle core uses [GNU GPL v3 or later](https://moodledev.io/general/license). See the [upstream licence text](https://github.com/moodle/moodle/blob/2df605b1e093248e8f8d1e2fc081fb3b1f65665f/COPYING.txt). |
| [PyYAML](https://github.com/yaml/pyyaml) | Runtime YAML parser (`PyYAML>=6.0,<7`) declared in [`worker/requirements.txt`](../worker/requirements.txt) for pipeline and adapter-contract validation. | [MIT licence](https://github.com/yaml/pyyaml/blob/main/LICENSE). Preserve the upstream copyright and permission notice when redistributing. |
| [MQ-EdTech Majordomo](https://github.com/MQ-EdTech/majordomo/tree/8ab12c4a1ac1d3c23e861f5ca9951e6cd3848115) | Analysis engine version (`4.5.17`) referenced by the pinned ingestion schema in [`classes/external.php`](../moodle/local/revisioningest/classes/external.php). | No project-wide licence was found at the pinned revision. Confirm access and redistribution rights with the maintainers. |
| [MQ-EdTech Zita](https://github.com/MQ-EdTech/Zita/tree/0f479da2b43830195d4d4ae4a805f75e48e636c9) | Processing static analyser (`v4.2.5`) referenced by the pinned ingestion schema in [`classes/external.php`](../moodle/local/revisioningest/classes/external.php). | [MIT licence](https://github.com/MQ-EdTech/Zita/blob/0f479da2b43830195d4d4ae4a805f75e48e636c9/LICENSE), copyright 2024 Adam Fulton. Preserve the upstream notice when distributing copies or substantial portions. |

## Runtime environments

Deployment typically runs [PHP](https://www.php.net/license/) 8.3 and [Python](https://docs.python.org/3/license.html) 3.10+. For synthetic Docker demonstration container tools (PostgreSQL, Apache, Eclipse Temurin, Apache Maven) and historical research evidence, see the [`testing` branch](https://github.com/leonyousif/continuous-formative-assessment-in-programming-education/tree/testing).

## Repository licence status

This repository has no declared project-wide licence. Citation identifies the work and does not grant reuse rights. Before licensing or redistributing the plugin, worker or documentation, confirm ownership, any institutional terms and the applicable upstream requirements for each. No third-party endorsement is implied.
