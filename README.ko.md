# Save Conversation SKILL

[English](README.md) | [简体中文](README.zh-CN.md) | [日本語](README.ja.md) | **한국어**

> 에이전트 세션을 저장소에 저장하세요. 대화는 원문 그대로 남기고, 비밀 정보는 지우고, 결정 사항은 기록합니다.

[![License: MIT](https://img.shields.io/badge/license-MIT-6e5aff?style=flat-square)](LICENSE)
[![Live Example](https://img.shields.io/badge/live_example-inspect_output-f59e0b?style=flat-square)](#실제-내보내기-예시)
[![Agent Skills](https://img.shields.io/badge/Agent_Skills-compatible-16d3b4?style=flat-square)](https://agentskills.io)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776ab?style=flat-square)](#개발-및-테스트)
[![Dependencies: stdlib only](https://img.shields.io/badge/dependencies-stdlib_only-0a0a0c?style=flat-square)](#개발-및-테스트)
[![Claude Code](https://img.shields.io/badge/Claude_Code-native-d97757?style=flat-square)](#주요-기능)
[![Codex](https://img.shields.io/badge/Codex-native-0a0a0c?style=flat-square)](#주요-기능)
[![Antigravity](https://img.shields.io/badge/Antigravity-native-4285f4?style=flat-square)](#주요-기능)
[![Follow @intellifor on X](https://img.shields.io/badge/follow-%40intellifor-0a0a0c?style=flat-square&logo=x)](https://x.com/intellifor)

<img src=".github/social-preview.png" alt="save-conversation이 생성하는 두 개의 Markdown 파일 예시: 비밀 정보가 가려진 채 스크립트로 내보낸 대화 기록과 결정 사항을 정리한 요약 노트." width="100%" />

<p align="center">
  <a href="docs/notes/conversations/2026-12-03-layer1-zero-config-redaction.md"><img src="https://img.shields.io/badge/%EC%8B%A4%EC%A0%9C_%EC%98%88%EC%8B%9C_%EB%B3%B4%EA%B8%B0_--_%EC%9A%94%EC%95%BD_%EB%85%B8%ED%8A%B8-16d3b4?style=for-the-badge" alt="실제 예시 보기: 요약 노트" /></a>
  &nbsp;&nbsp;
  <a href="docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md"><img src="https://img.shields.io/badge/%EC%8B%A4%EC%A0%9C_%EC%98%88%EC%8B%9C_%EB%B3%B4%EA%B8%B0_--_%EB%8C%80%ED%99%94_%EA%B8%B0%EB%A1%9D-6e5aff?style=for-the-badge" alt="실제 예시 보기: 대화 기록" /></a>
</p>

Save Conversation SKILL은 AI 코딩 에이전트 세션에서 화면에 보이는 내용을 수집하고, 민감 정보를 제거하고, 핵심을 정리해 서로 연결된 두 개의 Markdown 파일을 만듭니다. 두 파일 모두 공식 문서가 아닌 참고 자료입니다. 하나는 원문 그대로 결정적인 형식으로 내보낸 대화 기록이고, 다른 하나는 확정된 결정, 후보 방안, 남은 후속 작업을 정리한 요약 노트입니다. 덕분에 탐색 과정의 대화 기록을 공식 프로젝트 문서와 분명하게 분리해 둘 수 있습니다.

대화 기록은 스크립트가 결정적으로 내보내며 2단계 민감 정보 제거를 거칩니다. 먼저 자격 증명, 키, 로컬 경로를 자동으로 지우고, 이어서 모델이 의미 관점에서 해당 구간을 검토합니다. 이 과정에서 모델이 메시지 본문을 다시 입력하는 일은 없습니다. 미리 설치해 둔 전용 훅이 없어도 되며, 표준 에이전트 실행 환경(Claude Code, Codex, Cursor, Windsurf, Cline, Gemini CLI, OpenCode, Antigravity 등)에 바로 설치해 곧바로 사용할 수 있습니다.

공개 [Agent Skills (agentskills.io)](https://agentskills.io) 사양을 따르는 독립형 스킬 저장소입니다.

> 이 문서는 [영어 README](README.md)를 번역한 것입니다. 내용이 다를 경우 영어판을 기준으로 합니다.

---

## 실제 내보내기 예시

이 저장소는 자체 아키텍처 논의에 `save-conversation`을 직접 적용해 [`docs/notes/conversations/`](docs/notes/conversations/)에 저장했으며, `export_dialogue.py --verify`로 바이트 단위 검증을 마쳤습니다.

| 생성된 실제 파일 | 역할 | 확인할 수 있는 내용 |
| :--- | :--- | :--- |
| **[2026-12-03-layer1-zero-config-redaction.md](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction.md)** | 정리된 요약 노트 | `NON-AUTHORITATIVE` 표시, 확정된 아키텍처 결정, 후보 방안 비교, 보류된 방안, 후속 작업 체크리스트 |
| **[2026-12-03-layer1-zero-config-redaction-dialogue.md](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md)** | 민감 정보가 제거된 대화 기록 | `claude-code` 네이티브 추출(`COMPLETE`), `[REDACTED: local-path]` 및 `[REDACTED: credential]` 자동 마스킹, 제어 줄 필터링, `Commentary`와 `Final` 턴 구분 |

내보낸 대화 기록 발췌([전체 파일 열기](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md)):

```markdown
# Layer 1 Zero-Config Redaction Decision: Visible Dialogue Record

- Status: NON-AUTHORITATIVE
- Completeness: COMPLETE
- Tool: claude-code
- Date: 2026-12-03
- Summary Note: [2026-12-03-layer1-zero-config-redaction](2026-12-03-layer1-zero-config-redaction.md)
- Deterministic Filtering: embedded-control-lines: 1
- Redactions: 3
- Semantic Review: none

### User

... evaluate a design question: should we add a custom regex config flag to Layer 1
(for example loading org rules from [REDACTED: local-path] to catch internal ticket IDs
like ENG-4821 alongside secrets such as api_key=[REDACTED: credential], or keep Layer 1
strictly zero-config and handle context-dependent identifiers in Layer 2 ...
```

---

## 표준 디렉터리 구조

```text
save-conversation/
├── SKILL.md                      # 루트 스킬 정의(agentskills.io YAML frontmatter)
├── scripts/                      # 독립적으로 동작하는 결정적 Python 스크립트(표준 라이브러리와 git만 사용)
│   ├── prepare_dialogue.py       # 여러 소스에서 준비: 자동 탐색 / 저널 / 스테이징된 턴
│   ├── export_dialogue.py        # SHA256 검토 확인, Markdown 렌더링, 256 KiB 분할, --verify
│   └── hooks/                    # 선택 사항인 실시간 수집 도우미(일반적인 사용에는 필요 없음)
│       ├── conversation_capture.py
│       └── transcript_archive.py
├── references/                   # 필요할 때 불러오는 정책, CLI 가이드, 템플릿
├── assets/                       # 정적 템플릿(대상 저장소의 conversations README)
├── agents/                       # 선택 사항인 플랫폼 UI 메타데이터(openai.yaml)
├── tests/                        # 사양 계약 테스트와 보안 회귀 테스트
└── LICENSE                       # MIT 라이선스 — Copyright (c) 2026 Intellifor Lab
```

---

## 주요 기능

1. **표준 실행 환경이라면 어디서든 바로 사용 가능**
   - **네이티브 트랜스크립트 추출(`transcript-captured`, 훅 불필요)**: `prepare_dialogue.py --discover`는 현재 저장소에 해당하는 최신 로컬 세션 로그를 자동으로 찾아 파싱합니다. 대상은 `~/.claude/projects/`(Claude Code), `~/.codex/sessions/`(Codex), `~/.gemini/antigravity/brain/`(Antigravity, 압축 필드가 잘린 경우 검증된 `transcript_full.jsonl`로 보완)입니다. 내부 `thinking`, 도구 호출과 출력, 시스템 래퍼는 버전이 지정된 허용 목록을 통해 엄격하게 제외됩니다.
   - **범용 컨텍스트 스테이징 대체 경로(`context-staged`)**: 로컬 디스크에 트랜스크립트를 남기지 않는 IDE나 웹 환경(Cursor, Windsurf, Cline 등)에서는 화면에 보이는 턴을 `--messages-file`로 전달할 수 있습니다. 완전히 동일한 결정적 필터링, 제거 처리, 의미 검토, 바이트 단위 검증 과정을 거치며, `context-staged`(`PARTIAL`)로 사실대로 표시됩니다.
   - **선택 사항인 실시간 수집 훅**: 샌드박스 격리가 엄격한 저장소에서는 필요에 따라 `scripts/hooks/conversation_capture.py`를 연결할 수 있습니다.
2. **대상 저장소의 설정을 오염시키지 않음**
   - 기본적으로 `<repo>/.save-conversation/`을 비공개 스테이징 디렉터리로 사용하고, `.save-conversation/.gitignore`에 `*`를 자동으로 기록합니다(`pytest`, `ruff`와 같은 자기 무시 캐시 방식). `git status`와 `git add .`에는 전혀 영향을 주지 않으며, 대상 프로젝트 루트의 `.gitignore`를 수정할 필요도 없습니다. 저장소 루트에 추가될 수 있는 파일은 선택 사항인 `.save-conversation.json` 하나뿐이며, 처음 사용할 때 출력 디렉터리 질문에 답하면 기록됩니다.
3. **2단계 민감 정보 제거와 바이트 단위로 정확한 읽기 전용 검증**
   - 1단계는 비밀 값 할당, Bearer 토큰, 개인 키 블록, 로컬 홈 경로를 결정적으로 제거합니다. 2단계는 모델이 작성한 JSON 검토 매니페스트를 준비된 페이로드의 SHA256 다이제스트에 묶습니다. 매니페스트에는 0부터 시작하는 문자 구간 `[start, end)`만 들어가며, 메시지 본문은 복사하지 않습니다.
   - `--verify`는 분할된 모든 볼륨의 예상 출력 바이트를 다시 계산하고 `git diff --no-index --check`를 실행합니다. 파일이나 Git 인덱스는 변경하지 않습니다.

---

## 기록 저장 위치

기본적으로 기록은 작업 중인 저장소의 `docs/notes/conversations/`에 저장됩니다.

```text
<your-repo>/
├── .save-conversation.json              # 선택 사항. 선택한 출력 디렉터리를 저장합니다
└── docs/notes/conversations/            # 기본 출력 디렉터리
    ├── README.md                        # 처음 저장할 때 생성
    ├── YYYY-MM-DD-<topic>.md            # 정리된 요약 노트
    └── YYYY-MM-DD-<topic>-dialogue.md   # 대화 기록
```

어떤 저장소에서 이 스킬을 처음 사용할 때 다른 디렉터리를 선택할 수 있습니다. 에이전트가 기본값을 유지할지, 저장소 기준 상대 경로의 사용자 지정 디렉터리를 쓸지 한 번만 묻고, 그 답을 기억합니다. 나중에 바꾸려면 [선택적 저장소 설정](#선택적-저장소-설정-save-conversationjson)을 참고하세요.

---

## 설치 및 프로젝트 간 재사용

이 저장소는 "단일 스킬, 루트 `SKILL.md`" 표준을 따르므로 별도의 설치 스크립트가 필요 없습니다. 가장 빠른 방법은 에이전트에게 설치를 맡기는 것입니다. **모드 A**(머신 전역)와 **모드 B**(저장소 고정)를 자유롭게 함께 쓸 수도 있습니다.

### 빠른 설치: 에이전트에게 요청하기

저장소 URL을 코딩 에이전트에게 보내고 스킬을 설치해 달라고 요청합니다.

```text
이 스킬을 설치해 주세요: https://github.com/intellifor/save-conversation
```

에이전트는 영어 README를 읽고 아래의 모드 A 또는 모드 B로 스킬을 설치합니다. 원하는 방식이 있으면 "전역으로" 또는 "이 저장소에"라고 말해 주세요. 승인하기 전에 에이전트가 제안하는 명령을 확인하세요.

### 모드 A: 전역 설치(한 번 관리하고 어디서나 사용)

표준 `skills` CLI로 로컬의 여러 에이전트 환경에 전역 설치합니다.

```bash
# GitHub에서 전역 설치(@tag로 버전 고정 지원)
npx skills add intellifor/save-conversation -g

# 또는 자체 호스팅 Forgejo / Git URL에서 전역 설치
npx skills add ssh://git@<your-forgejo-host>/intellifor/save-conversation.git -g
```

또는 로컬에 체크아웃한 저장소를 표준 전역 스킬 디렉터리에 심볼릭 링크로 연결합니다(링크 이름은 `save-conversation`으로 유지합니다).

```bash
ln -s /path/to/save-conversation ~/.agents/skills/save-conversation
```

`~/.claude/skills/`, `~/.codex/skills/`, `~/.gemini/config/skills/`를 읽는 환경에서는 같은 링크를 해당 디렉터리에 둘 수 있습니다.

> 저장소에 프로젝트 범위의 `.agents/skills/save-conversation`도 있으면, 표준 실행 환경은 워크스페이스의 스킬을 자동으로 우선합니다. 그래서 모드 A와 모드 B는 문제없이 함께 쓸 수 있습니다.

### 모드 B: 저장소 고정 설치(팀 및 CI 저장소)

`skills` CLI로 현재 저장소에 설치합니다.

```bash
npx skills add intellifor/save-conversation
```

또는 기본 `git subtree`로 저장소에 포함시킵니다(Node.js에 의존하지 않으며 `git clone` 직후 바로 동작합니다).

```bash
# 저장소에 처음 포함시키기
git subtree add --prefix .agents/skills/save-conversation https://github.com/intellifor/save-conversation.git main --squash

# 업스트림 업데이트 가져오기
git subtree pull --prefix .agents/skills/save-conversation https://github.com/intellifor/save-conversation.git main --squash
```

---

## 선택적 저장소 설정 (`.save-conversation.json`)

`output_dir` 설정도 없고 기존 `docs/notes/conversations/` 디렉터리도 없는 저장소에서 스킬을 처음 실행하면, 에이전트는 기본 디렉터리를 유지할지 사용자 지정 디렉터리를 쓸지 묻고, 그 답을 `.save-conversation.json`의 `output_dir`로 저장합니다. 같은 질문을 다시 하지 않습니다. 이 파일은 스킬이 저장소 루트에 추가하는 유일한 항목입니다. 커밋하면 이 선택을 팀과 공유할 수 있고, 무시하면 로컬에서만 적용됩니다. 스킬 설치 자체는 어떤 코드도 실행하지 않으므로(`npx skills add`, 심볼릭 링크, `git subtree`에는 설치 훅이 없습니다) 이 질문은 설치할 때가 아니라 처음 사용할 때 나옵니다.

설정을 직접 지정하거나 변경하려면, 심볼릭 링크가 아닌 `.save-conversation.json` 파일을 저장소 루트에 두세요.

```json
{
  "output_dir": "docs/conversations",
  "require_captured_source": false
}
```

- `output_dir`: 안전한 저장소 기준 상대 출력 경로(심볼릭 링크, 상위 디렉터리 이동, 내부용 점 디렉터리는 거부됩니다).
- `require_captured_source`: `true`로 설정하면 `context-staged` 입력을 거부하고 `transcript-captured` 로그 또는 `--missing-source`만 허용합니다.

---

## 개발 및 테스트

Python 3.9+ 표준 라이브러리와 `git` CLI만 있으면 됩니다.

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

---

## 라이선스

[MIT 라이선스](LICENSE)로 배포됩니다.
Copyright (c) 2026 Intellifor Lab.
