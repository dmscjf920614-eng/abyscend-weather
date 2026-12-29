# weather.json

한국 도시 40곳의 지금 날씨와 몇 시간 뒤까지를 10분마다 파일 하나로 만듭니다 (지금 = 초단기실황 관측값, 뒤 = 예보).

- **날씨: 기상청** (단기예보 조회서비스 · 기상특보 조회서비스, 공공데이터포털 data.go.kr)
- 공공누리 제1유형 (출처표시) : https://www.kogl.or.kr/info/licenseType1.do
  - https://www.data.go.kr/data/15084084/openapi.do
  - https://www.data.go.kr/data/15000415/openapi.do
- 기상청 자료를 도시와 시간별로 골라 날씨 이름을 붙인 것으로, 기상청이 만든 파일이 아닙니다.
- 만드는 것 : `make_weather.py` · 때 : `.github/workflows/weather.yml`
- 인증키는 이 저장소 어디에도 없습니다 (GitHub Secrets).
