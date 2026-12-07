import re
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# 1. 페이지 기본 설정 및 타이틀
st.set_page_config(
    page_title="조치원 어울링 OD 흐름 시각화", layout="wide"
)
st.title("🚲 조치원 어울링 요일·시간대별 OD 이동 흐름 시각화")


# 2. 대여소 코드에서 숫자 추출 함수
def extract_station_num(code):
  nums = re.findall(r'\d+', str(code))
  return int(nums[0]) if nums else 0


# 3. 데이터 로드 (캐싱 처리)
@st.cache_data
def load_data():
  df_st = pd.read_csv('조치원_대여소_목록_2025Q4.csv')
  df_od = pd.read_csv('조치원_요일별_시간대별_OD_일평균_이용량.csv')

  df_st['st_num'] = df_st['대여소 아이디'].apply(extract_station_num)
  st_map = df_st.set_index('대여소 아이디').to_dict('index')

  df_od['start_num'] = df_od['시작 대여소'].apply(extract_station_num)
  df_od['end_num'] = df_od['반납 대여소'].apply(extract_station_num)

  return df_st, df_od, st_map


df_st, df_od, st_map = load_data()

# 4. 사이드바 인터페이스 설정
st.sidebar.header("🔍 필터 옵션")

days_list = ['전체', '월요일', '화요일', '수요일', '목요일', '금요일', '토요일', '일요일']
selected_day = st.sidebar.selectbox('요일 선택', days_list, index=0)

hours_list = ['전체'] + [f'{h}시' for h in range(24)]
selected_hour_str = st.sidebar.selectbox('시간대 선택', hours_list, index=0)

min_flow = st.sidebar.slider(
    '최소 일평균 OD 통행량 조건',
    min_value=0.0,
    max_value=30.0,
    value=0.2,
    step=0.1,
)

# 5. [핵심] 선택 조건에 따른 1차 날짜/시간 필터링
filtered_df = df_od.copy()

if selected_day != '전체':
  filtered_df = filtered_df[filtered_df['요일'] == selected_day]

if selected_hour_str != '전체':
  selected_hour = int(selected_hour_str.replace('시', ''))
  filtered_df = filtered_df[filtered_df['시간'] == selected_hour]

# 6. [핵심] 동일 OD(시작 대여소, 반납 대여소) 단위로 통행량 집계 (중복 선 제거)
agg_od = (
    filtered_df.groupby([
        '시작 대여소',
        '시작대여소명',
        '반납 대여소',
        '반납대여소명',
        'start_num',
        'end_num',
    ])
    .agg(
        일평균_통행량=('일평균_OD통행량', 'sum'),
        기간내_총통행건수=('기간내_총통행건수', 'sum'),
    )
    .reset_index()
)

# 자체 회귀 통행(시작=반납) 제외 및 최소 통행량 조건 적용
agg_od = agg_od[
    (agg_od['시작 대여소'] != agg_od['반납 대여소'])
    & (agg_od['일평균_통행량'] >= min_flow)
]

# 7. Plotly 버전 호환 객체 지정
Scatter_Class = getattr(go, 'Scattermap', getattr(go, 'Scattermapbox', None))
fig = go.Figure()

# 8. 대여소간 1:1 선 렌더링 (통행량에 따른 두께 표현)
for _, row in agg_od.iterrows():
  s_id = row['시작 대여소']
  e_id = row['반납 대여소']

  if s_id in st_map and e_id in st_map:
    start_info = st_map[s_id]
    end_info = st_map[e_id]

    # 색상 지정: 작은번호 -> 큰번호 (파란선), 큰번호 -> 작은번호 (빨간선)
    color = '#1E90FF' if row['start_num'] < row['end_num'] else '#FF4500'

    # 통행량 기반 선 두께 계산 (최소 1.5px ~ 통행량에 따라 가변 확장)
    line_width = max(1.5, min(22.0, row['일평균_통행량'] * 1.0))

    hover_text = (
        f"<b>출발:</b> {row['시작대여소명']} ({s_id})<br>"
        f"<b>도착:</b> {row['반납대여소명']} ({e_id})<br>"
        f"<b>선택 조건 합산 일평균 통행량:</b> {row['일평균_통행량']:.2f}건<br>"
        f"<b>기간 내 총 통행건수:</b> {row['기간내_총통행건수']}건"
    )

    fig.add_trace(
        Scatter_Class(
            lon=[start_info['경도'], end_info['경도']],
            lat=[start_info['위도'], end_info['위도']],
            mode='lines',
            line=dict(width=line_width, color=color),
            opacity=0.75,
            hoverinfo='text',
            hovertext=hover_text,
            showlegend=False,
        )
    )

# 9. 대여소 노드 마커 표시
fig.add_trace(
    Scatter_Class(
        lon=df_st['경도'],
        lat=df_st['위도'],
        mode='markers+text',
        marker=dict(size=11, color='#2C3E50'),
        text=df_st['대여소 이름'],
        textposition='top center',
        hoverinfo='text',
        hovertext=[
            f"<b>{r['대여소 이름']}</b><br>ID: {r['대여소 아이디']}"
            for _, r in df_st.iterrows()
        ],
        name='대여소 목록',
    )
)

# 10. 지도 중심 및 레이아웃 설정
map_config = dict(
    style='open-street-map',
    center=dict(lat=df_st['위도'].mean(), lon=df_st['경도'].mean()),
    zoom=12.8,
)

if hasattr(go, 'Scattermap'):
  fig.update_layout(
      map=map_config, margin=dict(l=0, r=0, t=30, b=0), height=750
  )
else:
  fig.update_layout(
      mapbox=map_config, margin=dict(l=0, r=0, t=30, b=0), height=750
  )

# 11. 대시보드 화면 구성
col1, col2 = st.columns([3, 1])

with col1:
  st.plotly_chart(fig, use_container_width=True)

with col2:
  st.subheader("📊 집계된 OD 주요 흐름")
  st.markdown("""
    **🎨 선 색상 및 두께 규칙**
    - 🔵 **파란선**: 작은 대여소 번호 $\\rightarrow$ 큰 대여소 번호
    - 🔴 **빨간선**: 큰 대여소 번호 $\\rightarrow$ 작은 대여소 번호
    - 📏 **선 두께**: 필터 조건 내 집계된 일평균 통행량 비례
    """)
  st.write(f"표출된 고유 OD 이동 축: **{len(agg_od):,}** 개 구간")

  top_od_display = (
      agg_od[['시작대여소명', '반납대여소명', '일평균_통행량', '기간내_총통행건수']]
      .sort_values(by='일평균_통행량', ascending=False)
      .rename(
          columns={
              '일평균_통행량': '일평균 통행량(건)',
              '기간내_총통행건수': '총 통행건수(건)',
          }
      )
      .head(15)
  )

  st.dataframe(top_od_display, hide_index=True)