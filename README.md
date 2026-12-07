# Taeyoon Kim — 홈페이지와 CV 관리

**학술 정보는 [`content/profile.json`](content/profile.json) 한 파일에서 수정합니다.**

저장하면 GitHub Actions가 메인 홈페이지, 논문 목록, 영문 CV PDF를 함께 생성하고 배포합니다.

- 홈페이지: https://ty-tlog.github.io/
- 논문 목록: https://ty-tlog.github.io/publications.html
- CV PDF: https://ty-tlog.github.io/cv.pdf
- [정보 수정하기](https://github.com/TY-tlog/TY-tlog.github.io/edit/main/content/profile.json)
- [자동 배포 상태](https://github.com/TY-tlog/TY-tlog.github.io/actions/workflows/pages.yml)

## GitHub에서 수정하는 순서

1. 위 **정보 수정하기** 링크를 엽니다.
2. 필요한 값을 수정합니다. 따옴표, 쉼표, 대괄호는 유지합니다.
3. **Commit changes**로 main에 저장합니다.
4. Actions에서 `Build and deploy academic website`가 녹색 체크가 되면 반영 완료입니다.

형식 오류가 나면 배포하지 않으며 기존 홈페이지가 유지됩니다. Actions의 실패한 작업에서 오류 메시지를 확인하고 파일을 고치면 다시 배포합니다. 웹페이지에서 이전 PDF가 보이면 새로고침하거나 다운로드해서 확인하세요.

## 어느 항목을 고치나요?

| 항목 | 내용 |
| --- | --- |
| `person` | 이름, 직위, 학과, 소속, 지역, 이메일, GitHub 주소 |
| `people` | 지도교수와 공저자. `self`는 본인이므로 등록하지 않습니다. |
| `education` | 학력. 배열의 순서대로 표시됩니다. |
| `affiliations` | 연구원 소속 및 직위 |
| `research` | 연구 소개, 관심 분야, 최근 연구 |
| `papers` | 논문 제목, 저자, 상태, 연도, 저널명, DOI, 초록, 링크 |

홈페이지와 CV는 각 문서에 맞는 요약 수준으로 생성됩니다. 예를 들어 긴 초록은 논문 페이지에만 표시하지만 제목·저자·상태·DOI는 CV에도 반영됩니다. 갱신 날짜는 이 데이터 파일을 수정한 Git 커밋의 날짜(한국 시간)로 자동 설정됩니다.

### 논문이 accept되면

해당 논문의 `status`와 `venue`를 바꿉니다. 아래는 형식 설명용 예시이며 현재 논문 정보가 아닙니다.

```json
"status": "accepted",
"year": null,
"venue": "실제 저널명",
"doi": ""
```

게재 후에는 `status`를 `published`로 바꾸고 **실제 게재 연도**를 정수로 넣습니다. DOI가 있으면 `10.xxxx/...` 부분만 넣습니다. 논문 페이지·메인 요약·소식·CV의 상태가 함께 바뀝니다.

상태는 `submitted`, `preprint`, `accepted`, `published` 중 하나입니다. `accepted`에는 저널명이, `published`에는 저널명과 연도가 필요합니다. 모르는 연도는 `null`, 없는 DOI는 `""`로 둡니다.

### 논문을 추가하려면

`papers`의 기존 객체를 복사해 쉼표로 구분하여 추가합니다.

- `id`: `new-paper`처럼 고유한 영문 소문자·숫자·하이픈 조합. 페이지 링크에 쓰이므로 등록 후에는 유지하세요.
- `authors`: 저자 순서대로 `people`의 키를 넣습니다. 본인은 `"self"`입니다.
- `equal_contributors`: 동등 기여 저자의 키 목록. 해당 사항이 없으면 `[]`.
- `title`, `summary`, `abstract`: HTML 태그 없이 일반 텍스트를 입력합니다.
- `links`: `{"label": "Code", "url": "https://..."}` 형식으로 추가합니다.

분류는 게재 논문 → 게재 승인 논문 → 프리프린트 → 투고 원고 순이며, 각 분류 안에서는 입력 순서를 따릅니다. 최신 항목을 배열 앞에 추가하세요. CV는 내용이 많아지면 자동으로 다음 페이지로 이어집니다.

### 학력이 바뀌면

- `start_year`, `end_year`: 연도는 숫자, 재학 중인 종료 연도는 `null`.
- `entry_only: true`: 입학 사실만 확인된 항목. 졸업을 의미하지 않습니다.
- 졸업이 확인되면 `entry_only: false`와 실제 종료 연도를 입력하고 `program`, `note`도 실제 학위 상태에 맞게 바꾸세요.
- `advisor`: `people`에 등록된 키 또는 `null`.
- 박사학위 취득 후에는 `person.role`과 `education.note`를 같은 파일에서 함께 갱신합니다. 자동으로 학위 취득을 추정하지 않습니다.

## 로컬에서 미리보기

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/build.py
python3 -m http.server 8000 --directory _site
```

`http://localhost:8000/`를 엽니다. 실제 결과는 `_site/`에 생성됩니다. **생성된 HTML/PDF를 직접 편집하지 마세요.** 다음 빌드에서 덮어씁니다. `.venv/`와 `_site/`는 Git에 올라가지 않습니다.

## 구현 구조

- `content/profile.json`: 학술 정보의 단일 원본
- `scripts/build.py`: 데이터 검증, HTML과 PDF 생성
- `styles.css`: 기존 사이트 스타일
- `tests/test_build.py`: 동시 반영, 상태 전환, 링크, 여러 페이지 CV, 오류 방지 검사
- `.github/workflows/pages.yml`: 검사 → 생성 → GitHub Pages 배포

첫 논문 코드 저장소: https://github.com/TY-tlog/PLB-NGRC (공동저자의 원본 저장소를 포크)

## Google 검색 노출 관리

빌드 시 페이지별 제목·설명, canonical URL, Open Graph, Person/ProfilePage 구조화 데이터,
`robots.txt`, `sitemap.xml`을 생성합니다. 이름·소속·연구 분야는 기존 프로필에서 가져옵니다.
검색 노출과 순위는 Google이 결정하며 즉시 반영되지는 않습니다.

Search Console에서 URL 접두어 속성 `https://ty-tlog.github.io/`를 추가하고 HTML 태그 인증을 선택하세요.
발급받은 `content` 값만 `content/profile.json`의 최상위 필드로 추가하면 자동 배포됩니다:

```json
"seo": {"google_site_verification": "발급받은 실제 content 값"}
```

배포 후 소유권 확인을 완료하고 `https://ty-tlog.github.io/sitemap.xml`을 제출하세요.
URL 검사에서 홈페이지와 논문 페이지의 색인 생성을 요청할 수 있습니다.
검증용 값이 없으면 해당 태그는 출력하지 않습니다.

개인 도메인을 연결할 때는 먼저 도메인 소유권 확인, DNS, GitHub Pages의 Custom domain 및 HTTPS를 설정한 뒤
`person.website`를 새 대표 HTTPS 주소로 변경하세요. 그러면 CV 링크·canonical·사이트맵도 함께 갱신됩니다.
도메인을 변경하는 것만으로 DNS나 호스팅 설정이 자동으로 변경되지는 않습니다.
