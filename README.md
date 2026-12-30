# Market & Portfolio Risk Intelligence (M/PRI)

한국·미국 시장의 스트레스 신호를 모니터링하고, 가상 포트폴리오의 **수익 기여도 · 벤치마크 대비 성과요인 · 비중 변경에 따른 위험 변화**를 분석하는 웹 대시보드입니다. AI 퀀트 과정 프로젝트로 만들었고, AWS에서 운영 중입니다.

*A live web dashboard for Korea and US market stress monitoring, portfolio performance attribution and risk analysis, with Korean and English interfaces.*

**[사이트 열기 · Live site](https://mpri.hbgma4wzzydww.ap-northeast-2.cs.amazonlightsail.com/) · [포트폴리오 분석 · Portfolio](https://mpri.hbgma4wzzydww.ap-northeast-2.cs.amazonlightsail.com/portfolio) · [조기경보 백테스트 · Backtest](https://mpri.hbgma4wzzydww.ap-northeast-2.cs.amazonlightsail.com/validation) · [발표자료 · Slides](https://jm973279.github.io/market-portfolio-risk-signals-intelligence/presentation/)**

## 한국 점수 원천 공개 지연

일일 수집은 원본 runner를 임시 스냅샷에서 실행하며, `qsignals/_collection_worker.py`가 한국 필수 채널의 공통 관측일까지 계산 구간을 제한합니다. 예를 들어 주가·변동성·국고채는 11/20, 회사채는 11/19까지 있으면 11/19까지만 검증하고 11/20은 `DELAYED`로 표시합니다. 원천별 실제 관측일과 수집 기록, 기대일은 유지하며 값을 보간하거나 날짜를 바꾸지 않습니다. 각 채널의 중간 결측, 과거 재현 불일치, 모델 검증 실패는 계속 차단합니다. 기존 지연 허용 거래일 초과 경보도 유지합니다.

대기 중에는 기존 점수·가격 CSV와 출처 기록을 보존하고, 재현 검증을 통과한 수집 상태만 갱신합니다. 상태 파일의 `scoreRunId`는 점수 발행 실행, `runId`는 최신 수집 상태 실행을 가리킵니다. 신규 한국 점수는 필수 원천이 모두 도착해 `CURRENT` 검증을 통과한 실행에서 게시합니다. 원본 파일은 수정하지 않으며 적용한 adapter의 SHA-256을 수집 요약과 게시 출처에 남깁니다. GitHub 원본 저장소·ref·수신 경로는 그대로입니다.

## 담당 작업 · My contribution

- **포트폴리오 성과분석 웹/API**를 설계·구현했습니다. 종목별 수익 기여도와 Brinson–Fachler 성과요인을 계산하고, 각각의 합이 포트폴리오 수익률과 벤치마크 대비 초과수익에 정확히 맞는지 테스트로 검증했습니다. ([구현 기록 PR #2](https://github.com/JM973279/market-portfolio-risk-signals-intelligence/pull/2))
- 같은 기간·벤치마크에서 **비중 변경 전후의 연율 변동성과 위험 기여도**를 비교하는 기능을 만들었습니다.
- 원화(국내 주식·ETF)와 달러(미국 ETF) 포트폴리오를 지원하고, 화면과 API 응답을 한국어·영어로 제공합니다.
- 이 저장소의 **데이터 수집·검증 자동화(GitHub Actions)와 AWS Lightsail 배포**를 운영합니다.

*I designed and built the portfolio analytics web app and API: per-holding return contribution and Brinson–Fachler attribution, each tested to reconcile exactly with the portfolio return and the excess return over the benchmark, plus a like-for-like comparison of volatility and risk contributions before and after a weight change. KRW and USD portfolios, Korean and English. I also run the repository's automated data collection and verification (GitHub Actions) and its AWS Lightsail deployment.*

## 화면 · Pages

| 화면 · Page | 내용 · What you can see |
| --- | --- |
| [포트폴리오 분석 · Portfolio](https://mpri.hbgma4wzzydww.ap-northeast-2.cs.amazonlightsail.com/portfolio) | 과거 가상성과, 종목별 수익 기여도, KODEX 200(원화)·SPY(달러) 대비 성과요인, 비중 변경 전후 위험 비교 · Past performance, contributions, attribution against the benchmark, and risk before/after a weight change |
| [한국 시장 · Korea](https://mpri.hbgma4wzzydww.ap-northeast-2.cs.amazonlightsail.com/korea) · [미국 시장 · US](https://mpri.hbgma4wzzydww.ap-northeast-2.cs.amazonlightsail.com/us) | 시장 스트레스 지수(MSI)와 V1 위험 점수의 흐름, 한국은 시장 확산도와 개장 전 미국 가격 참고 · Market Stress Index and V1 risk score; Korea adds breadth and a US pre-open reference |
| [조기경보 백테스트 · Backtest](https://mpri.hbgma4wzzydww.ap-northeast-2.cs.amazonlightsail.com/validation) | 표본 외 예측으로 10거래일 내 스트레스 경보 평가, 기준 조정과 연도별 정밀도·재현율 · Out-of-sample 10-day stress alerts with adjustable thresholds |
| [급락 시나리오 · Sell-offs](https://mpri.hbgma4wzzydww.ap-northeast-2.cs.amazonlightsail.com/cases) | KOSPI 200·SPY 과거 급락의 낙폭, 직전 위험 점수, 사전 경보 여부 · Past sell-offs by drawdown, prior risk score and whether an alert came first |
| [데이터와 방법론 · Methodology](https://mpri.hbgma4wzzydww.ap-northeast-2.cs.amazonlightsail.com/sources) | 원천, 관측일, 계산 방법 · Sources, observation dates and methods |

## 시스템 구성 · Architecture

```mermaid
flowchart LR
  P["Data providers<br/>Yahoo · KRX · ECOS · FRED"] --> A["GitHub Actions<br/>collect · verify · test"]
  A -->|"verified snapshots<br/>+ SHA-256 provenance"| G[("GitHub main<br/>data/")]
  G --> D["Deploy workflow<br/>build images · site check"]
  D --> L["AWS Lightsail<br/>Next.js web + Python API"]
  U(["Browser"]) --> L
```

- **서비스는 외부 제공처를 직접 호출하지 않습니다.** GitHub Actions가 수집·검증해 저장소에 올린 스냅샷만 읽습니다. 가격 관측일과 위험 추정일을 따로 기록하고, 검증에 실패하면 마지막 검증본을 유지합니다.
- **한국과 미국은 독립적으로 갱신됩니다.** 한 시장의 원천이 늦거나 실패해도 다른 시장은 게시됩니다.
- **배포 전후로 검사합니다.** 이미지를 runner에서 띄워 모든 화면과 데이터 일치를 확인한 뒤 배포하고, 배포 후 실서비스 검사가 실패하면 이전 배포로 되돌립니다. AWS 권한은 GitHub OIDC 단기 자격증명을 씁니다.

*The service never calls data providers directly: it serves only snapshots that GitHub Actions collected, verified and committed. Korea and US refresh independently. Each deploy is checked before and after going live and rolled back on failure.* 자세한 일정과 실패 처리: [운영 문서 · Operations](docs/operations.md)

## 기술 스택 · Tech stack

- **Web:** Next.js 16, React 19, TypeScript
- **Analytics API:** Python 3 (표준 라이브러리 중심 · standard library first), 단위 테스트 229개 · 229 unit tests
- **Data & automation:** GitHub Actions (수집·검증·배포 workflow 9개 · 9 workflows), SHA-256 provenance
- **Infrastructure:** Docker, AWS Lightsail Container Service (Seoul), GitHub OIDC
- **Data:** Yahoo Finance (가격 · prices), KRX Open API (KOSPI 200·VKOSPI 지수 · indices), 한국은행 ECOS·FRED (금리 · rates)

## 검증과 해석 · Validation

- **성과와 위험** — 과거 수정종가로 만든 가상 포트폴리오입니다. 성과요인의 합은 벤치마크 대비 초과수익과 정확히 맞습니다. [포트폴리오 계산 방법](docs/portfolio.md)
- **경보와 급락 사례** — 표본 외 백테스트와 동결 V1 모델의 운영 추론을 구분합니다. [급락 진단 결과](reports/event_diagnostics.md) · [신호 실험](reports/signal_checks.md)
- **개장 전 미국 가격** — 한국 화면의 EWY·SOX 수익률은 표시 전용 참고값이며 점수와 모델을 바꾸지 않습니다. 과거 빈도이지 예측 확률이 아닙니다.

*Hypothetical portfolios from adjusted closes; attribution reconciles exactly. Out-of-sample backtests are kept apart from the frozen V1 model's operational inference. The US pre-open figures are a display-only reference, not forecasts.*

## 저장소 구조 · Repository layout

| 경로 · Path | 내용 · Contents |
| --- | --- |
| `frontend/` | Next.js 사이트 · web app |
| `qsignals/` | 포트폴리오 분석 API, 데이터 수집·검증, 점수·진단 · portfolio API, collectors, scores and diagnostics |
| `market_engine/` | 급락 시나리오 생성 · sell-off scenario builder |
| `data/` | 검증된 스냅샷과 provenance · verified snapshots and provenance |
| `reports/` | 진단·신호 실험 결과 · diagnostics and experiments |
| `tests/` | 단위 테스트 · unit tests |
| `infra/aws/`, `.github/workflows/` | 배포와 자동화 · deployment and automation |

## 로컬 실행 · Run locally

```bash
docker compose -f infra/aws/compose.yaml up --build   # http://localhost:3300
python3 -m unittest discover -s tests -t .            # tests
```

## 관련 저장소 · Related

- [연구 코드 · Research code](https://github.com/JM973279/market-portfolio-risk-intelligence) — 초기 시장 스트레스 모델 검증과 포트폴리오 위험 연구
- [Docker 실행 도구 · Docker runner](https://github.com/JM973279/market-portfolio-risk-dashboard-docker) — 연구용 원본의 로컬 실행

## 수집 상태와 점수 게시 이력

GitHub Actions는 매일(주말 포함) 09:07 KST에 전체 수집을 실행하고 12:07·16:07에 재확인합니다.
재확인은 FRED DBAA·DGS10에 게시 점수일보다 새로운 공통 관측일이 있을 때 전체 배치를 실행합니다.
한국 점수가 저장된 KRX 달력의 기대일보다 늦으면 FRED 조회 없이 한국 재시도도 유지합니다.
오전·수동 실행은 재확인 장애와 관계없이 실행됩니다. 예약 실행은 GitHub 사정으로 지연될 수 있습니다.

`data/input/collection_status.json`은 최신 수집 확인 시각·시장별 상태·기대일·원천별 관측일·지연 원천입니다.
`provenance.json`과 `us_provenance.json`은 점수를 게시한 당시의 출처 이력이며 최신 수집 상태와 구분합니다.
화면의 운영 JSON은 최신 수집 상태를 반영하되, 점수 CSV와 점수 게시 출처·실제 관측일은 유지합니다.
새 점수가 없어도 수집 상태는 게시합니다. Actions Summary의 `Collection and score freshness`에서
실행 성공과 점수 최신성을 따로 확인할 수 있습니다. 자료가 늦으면 기존 점수는 마지막 유효 점수로 표시합니다.
외부 조회는 Actions 수집 단계에만 두며 웹/API는 GitHub 검증본만 읽습니다.

## 새 입력의 후속 재계산

`Recalculate derived data`는 점수·진단·야간 가격·한국/미국 포트폴리오·거래일 달력 수집이
끝나면 최신 `main`을 읽어 운영 JSON, 이벤트 진단, 신호 보강 보고서, 개장 전 참고 자료,
한국·미국 시나리오와 정적 대시보드를 재계산합니다. 수집이 일부 실패해도 검증본을 게시한
경우가 있어 성공/실패 실행을 모두 확인합니다. 직접 입력/계산 코드 변경, 수동 실행과
4시간 간격 보완 실행도 지원합니다. GITHUB_TOKEN이 만든 데이터 커밋은 push workflow를
깨우지 않으므로 `workflow_run`으로 연결합니다.

`frontend/public/data/derived-status.json`에 결과별 입력·계산 코드·출력 SHA-256을 기록합니다.
입력이 같고 출력도 일치하면 건너뛰며, 출력 누락·변조 시 다시 계산합니다. 어느 계산이든
실패하면 이번 계산의 출력을 모두 되돌리고 게시하지 않습니다. 계산 도중 main이 바뀌면
최신 입력으로 다시 계산하며, 게시 후 기존 Lightsail 검증·배포 workflow를 실행합니다.
외부 제공처 호출과 원천 수집은 추가하지 않습니다.

포트폴리오 위험·수익 계산은 API 요청마다 GitHub의 검증된 스냅샷에서 실행됩니다.
고정 연구 export(`global-markets.json`, `korea-monitor.json`)는 이 작업이 새로 생성하지 않습니다.
시나리오는 기존 저장 가격·점수로 재계산하며 `asOf`는 실제 가격 관측일입니다. 입력에
새 가격이 없으면 파일을 다시 만들어도 가격 기준일을 새 날짜로 올리지 않습니다.

### 독립 계산 자동 검증

`python3 -m qsignals.independent_checks --out /tmp/calculation-validation.json`은 생산 계산
함수를 정답으로 재사용하지 않고 저장된 CSV/JSON에서 별도 수식으로 대조합니다.
한국·미국 포트폴리오 대표 4개 표본의 수익률·손익·변동성·낙폭·수익/위험 기여도·상관계수·
단변량 회귀계수·스트레스 손익, 모든 저장 시나리오의 낙폭/회복/요약, 개장 전 수익률과
역사적 구간 통계, 이벤트 진단, 운영 점수/출처 일관성을 검사합니다.

재계산 workflow는 입력이 같아 빌더를 건너뛴 경우에도 독립 검사를 실행하며, 검사 실패 시
이번 계산 출력을 원복하고 게시하지 않습니다. 배포 workflow도 이미지 빌드/업로드 전에
같은 검사를 실행해 실패한 저장본의 배포를 막습니다. 기존 수집 workflow의 원천 저장은
유지하므로, 검증 실패가 새 원천 자료 수집 자체를 막지는 않습니다.

성공 기록은 `reports/calculation_validation.json`에 검증 대상 입력 해시와 함께 저장합니다.
실패 시 기존 성공 기록을 보존하고, 새 실패 내역은 Actions 로그와 14일 보관 artifact
`independent-calculation-validation`에서 확인합니다. 허용 오차는 일반 수치 1e-10,
표본 포트폴리오 손익 금액은 1e-6이며, 6자리로 저장한 이벤트 수치는 반올림 오차를 허용합니다.
NaN·무한대·누락된 결과는 통과시키지 않습니다. 연구용 OOS 점수와 사후 재현 추론은 구분합니다.
이 검사는 모델 추론의 원천부터 재실행, 외부 제공처 값의 진위 검증, 모든 사용자 비중 조합을
대체하지 않습니다. 원천 저장소/ref, 수집 경로, 점수와 가격의 실제 관측일은 변경하지 않습니다.

### 성공 완료 이메일

Lightsail 실제 배포와 사이트 검증이 모두 성공하면 `email_report` job이 배포한 커밋의
관측일·시장별 CURRENT/DELAYED 상태·포트폴리오 입력일·독립 검증 결과·사이트/실행 링크를
이메일로 보고합니다. 변경 없음으로 건너뛴 실행, 실패, 롤백에는 성공 메일을 보내지 않습니다.
시장 원천이 지연됐어도 배포 검증은 성공할 수 있으므로 본문에 지연 상태와 실제 날짜를 명시합니다.
메일 발송 실패는 별도 job으로 표시하며 이미 검증한 서비스 배포를 되돌리지 않습니다.

발송에는 서울 리전 SNS `mpri-success-reports`와 기존 GitHub OIDC 배포 역할을 사용합니다.
AWS 관리자 인증이 유효한 환경에서 한 번 설정합니다(구독 확인 메일이 발송됩니다).

```bash
AWS_REGION=ap-northeast-2 REPORT_EMAIL='수신주소@example.com' bash infra/aws/setup_success_email.sh
```

`AWS Notifications` 메일의 **Confirm subscription**을 눌러야 수신이 활성화됩니다.
설정 스크립트는 해당 topic의 Publish/ListSubscriptionsByTopic 권한만 기존 역할에 추가하며,
Lightsail 권한과 데이터 수집 설정은 유지합니다. 발신은 AWS Notifications이고 수신 주소를
저장소에 기록하지 않습니다. 이메일 전달 완료가 아니라 SNS 메시지 접수까지를 Actions에서 확인합니다.
이메일은 실제 배포 성공 중 한국시간 하루 최대 1회, AWS UTC 청구월 기준 최대 30건으로 제한합니다.


이메일 발송 전 `data/notifications/email-budget.json`에 사용량을 먼저 예약·저장합니다.
GitHub 저장 실패, 한도 도달, 동일 배포 재실행에는 SNS 발송을 하지 않습니다. SNS 전송이 실패해도
예약량은 되돌리지 않아 재시도로 한도를 넘기지 않습니다. 새 AWS 저장·집계 서비스를 추가하지 않습니다.
수신자는 1명만 허용하고, 31일인 달도 30건 이후에는 다음 달까지 메일을 생략합니다.
이 한도는 이 보고 기능만 관리합니다. SNS 무료 한도는 AWS 계정 전체의 다른 이메일 알림과
합산되므로, 다른 SNS 사용이나 별도 AWS 서비스의 비용까지 0원으로 보장하는 설정은 아닙니다.
