# D 백엔드 인프라

자취방 원격 케어 시스템(SAD v1.4)의 D 역할 저장소입니다. 클라우드 VM 1대의 Docker Compose로
nginx, Node.js Gateway(`node-service`), Cloud Server(C), MQTT 브로커(Mosquitto), PostgreSQL, Redis, Prometheus를 함께 실행합니다.

> **로그인 기능과 Keycloak은 사용하지 않습니다.** 웹은 인증 없이 Gateway를 사용하고 모든 요청은 방 사용자 한 명(`ROOM_USER_ID`)으로 처리됩니다.
> 그래서 80번 포트에 접속할 수 있는 사람은 누구나 기기를 제어할 수 있으므로, 시연은 신뢰할 수 있는 망에서만 합니다.
> Cloud Server → Gateway 알림은 내부망 전용 `POST /internal/notifications` + `X-Internal-Key`입니다.

실행·연동 방법은 [D 백엔드 인프라 가이드](docs/NODE_BACKEND.md)를 따르세요.

## 포함 범위

| 경로 | 내용 |
| --- | --- |
| `compose.yaml` | 전체 구성. 외부 공개 포트는 nginx 80과 Mosquitto 8883(TLS)뿐 |
| `node-service` | Gateway: REST·WebSocket 중계, 알림 이력·FCM(선택)·중복 차단, 내부 알림 API, Prometheus 지표 |
| `infra/nginx` | 웹 정적 파일 제공, /api·/ws 중계, /internal·/actuator 차단 |
| `infra/mosquitto` | 브로커 설정, ACL, TLS 인증서 생성 스크립트 |
| `ai` | 환경 기반 기준값 추천 스크립트(Python, 하루 1회). 최근 7일 실내 온습도로 제습기 켜기·끄기 습도 추천 |
| `infra/prometheus` | 지표 수집과 경보 규칙 |
| `infra/alertmanager` | 팀 채널 경보 통지 (선택 `alerting` 프로필) |
| `infra/grafana`, `infra/loki`, `infra/alloy` | 대시보드·로그 수집 (선택 `observability` 프로필) |
| `gateway-service`, `notification-service` | v1.1 Java 구현 참고 자료(ADR-004, 사용하지 않음) |

## 빠른 실행

backend, cloud-server, frontend 저장소를 같은 폴더에 나란히 둡니다.

```bash
node node-service/scripts/setup-env.js
sh infra/mosquitto/gen-certs.sh
docker compose up -d --build
node node-service/scripts/smoke-docker.js
```

- 웹: http://localhost (frontend에서 `npm run build`한 결과를 제공)
- Prometheus: http://127.0.0.1:9090

## 다음 연동 지점

- [x] C Cloud Server를 같은 Compose에서 실행 (`http://cloud-server:3000`, PostgreSQL·Mosquitto 연결)
- [x] ~~Keycloak 로그인~~ — 로그인 기능 제거, Keycloak 삭제 ([인증 정책](docs/NODE_BACKEND.md#인증-정책-로그인-없음))
- [x] 내부 알림 API `POST /internal/notifications` (X-Internal-Key) 와 WebSocket `notification.new`
- [x] Mosquitto: 계정·ACL·TLS 8883 ([가이드](docs/NODE_BACKEND.md#mqtt-브로커-mosquitto))
- [x] nginx 80에서 웹·API 제공, 내부 경로 차단
- [x] Grafana/Loki 대시보드와 로그 보존 정책 (선택 프로필)
- [x] Alertmanager 경보 통지 (선택 프로필), Redis·C 서버 readiness 검사
- [x] C 서버 연동 요청 반영: 기기 명령 `Idempotency-Key` 전달, `CLOUD_HEALTH_PATH=/health`
- [x] 백엔드 연동 요청 사항(E, 2026-11-18) D-1: WebSocket `forecast.update`·`recommendation.new` 중계
- [x] D-2: CI 복구 (`npm audit fix`, 취약점 0)
- [x] D-3: 프론트 답변 반영 — `.env` 없이 빌드하면 같은 출처 사용, 알림 `read`는 프론트가 처리 ([프론트 연동](docs/NODE_BACKEND.md#프론트-연동))
- [x] E 담당: 로그인 화면 없이 같은 출처(nginx)로 빌드, `notification.new` 표시 (frontend PR #5)
- [x] SAD v1.3: 웹 로그인 제거(ADR-019) 반영
- [x] C 담당 (요청 사항 C-1~C-4): 측정값 null 허용, v1.2 API 4종, 알림을 `GATEWAY_INTERNAL_NOTIFICATIONS_URL` + `X-Internal-Key`로 전송, 기기 초기값·상태 출처
- [x] SAD v1.4 반영: 창문·가전 LED, MC-38, 엣지 10분 타이머, 환경 데이터 기반 AI 추천, MQ-2 유해가스(`gasDetected`는 Gateway가 그대로 전달, 알림 `data.type` `gas.*`)
- [ ] SAD v1.4 연동 요청 사항(A·B·C·E) 처리 확인 — 프로젝트 폴더의 `연동_요청사항_SAD_v1.4.docx`
- [ ] A 담당: edge_agent에 MQTT CA 파일 옵션 추가(또는 Pi에 CA 등록), 계정 `room-001`·TLS 8883 사용
- [x] VM 확보와 방화벽(80, 8883만 허용), 과금 알림 설정 — Azure for Students Korea Central B2ls_v2 ([VM 배포](docs/NODE_BACKEND.md#azure-vm-배포-2026-11-18-구성))
- [x] AI 환경 기반 기준값 추천 (SAD 4.1 ②, D 담당): [`ai/recommend_thresholds.py`](ai/recommend_thresholds.py), VM cron 하루 1회 (`docker compose --profile ai run --rm ai-recommend`). 1시간 뒤 온습도 예측은 C 담당
