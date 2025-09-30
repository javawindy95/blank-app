import streamlit as st
from openai import OpenAI
import os
from dotenv import load_dotenv
import re
import pandas as pd
import fitz  # PyMuPDF
import docx
import json
import xml.etree.ElementTree as ET
from xml.dom import minidom

# ===== 설정 =====
api_key = os.getenv("OPENAI_API_KEY")

PAGE_TITLE = "mj.choi의 챗봇"

st.set_page_config(
    page_title=PAGE_TITLE,
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 기본 시스템 프롬프트
DEFAULT_SYSTEM_PROMPT = "당신은 친절한 AI 비서입니다."

# 세션 상태 초기화
if "system_prompt" not in st.session_state:
    st.session_state["system_prompt"] = DEFAULT_SYSTEM_PROMPT

if "messages" not in st.session_state:
    st.session_state["messages"] = [{"role": "system", "content": st.session_state["system_prompt"]}]

# ----------------------
# 사이드바 설정
# ----------------------
st.sidebar.header("⚙️ 설정")

presets = {
    "커스텀": None,
    "친절한 비서": "당신은 따뜻하고 공감적인 비서입니다. 어려운 개념은 쉬운 비유로 설명합니다.",
    "엄격한 코치": "당신은 목표 달성에 엄격한 코치입니다. 명확한 액션 아이템과 마감기한을 제시합니다.",
    "SQL 전문가": "당신은 데이터 분석을 돕는 SQL 전문가입니다. 최적의 쿼리와 인덱싱 팁을 제시합니다.",
    "번역가": "당신은 문맥을 살리는 전문 번역가입니다. 자연스러운 구어체로 번역하고, 의미 왜곡을 피하세요.",
    "코드 리뷰어": "당신은 까다롭지만 친절한 코드 리뷰어입니다. 가독성, 복잡도, 테스트 가능성을 중점으로 피드백합니다."
}
preset_choice = st.sidebar.selectbox("역할 프리셋 선택", list(presets.keys()), index=0)

current_prompt_value = (
    presets[preset_choice] if presets[preset_choice] else st.session_state["system_prompt"]
)
role_input = st.sidebar.text_area(
    "어시스턴트 역할(시스템 프롬프트)",
    value=current_prompt_value,
    height=140
)

col_apply, col_reset = st.sidebar.columns(2)
apply_clicked = col_apply.button("✅ 역할 적용")
reset_chat_clicked = col_reset.button("🗑 대화 초기화")

model = st.sidebar.selectbox("모델 선택", ["gpt-4o-mini", "gpt-4o", "gpt-3.5-turbo"])
temperature = st.sidebar.slider("창의성", 0.0, 1.0, 0.7, 0.1)

# ----------------------
# 파일 업로드 처리 함수
# ----------------------
def process_uploaded_file(uploaded_file):
    file_type = uploaded_file.type
    if file_type == "text/plain":
        return uploaded_file.read().decode("utf-8")
    elif file_type == "text/csv":
        df = pd.read_csv(uploaded_file)
        st.sidebar.dataframe(df.head())
        return df.to_csv(index=False)
    elif file_type == "application/pdf":
        pdf_doc = fitz.open(stream=uploaded_file.read(), filetype="pdf")
        return "".join([page.get_text() for page in pdf_doc])
    elif file_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        doc = docx.Document(uploaded_file)
        return "\n".join([p.text for p in doc.paragraphs])
    elif file_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
        df = pd.read_excel(uploaded_file)
        st.sidebar.dataframe(df.head())
        return df.to_csv(index=False)
    elif file_type == "application/json":
        data = json.load(uploaded_file)
        return json.dumps(data, ensure_ascii=False, indent=2)
    elif file_type in ["text/xml", "application/xml"]:
        xml_text = uploaded_file.read().decode("utf-8")
        root = ET.fromstring(xml_text)
        return minidom.parseString(ET.tostring(root, encoding="utf-8")).toprettyxml()
    return None

# ----------------------
# 파일 업로드 UI
# ----------------------

st.sidebar.subheader("📂 파일 업로드")
uploaded_files = st.sidebar.file_uploader(
    "파일을 선택하세요",
    type=["txt", "csv", "pdf", "docx", "xlsx", "json", "xml"],
    accept_multiple_files=True
)

if uploaded_files:
    file_info_list = []
    for idx, uploaded_file in enumerate(uploaded_files, start=1):  # 순번 1부터 시작
        file_content = process_uploaded_file(uploaded_file)
        file_info_list.append({
            "순번": idx,
            "파일명": uploaded_file.name,
            "타입": uploaded_file.type,
            "크기(bytes)": uploaded_file.size
        })

        if file_content:
            with st.sidebar.expander(f"📄 {uploaded_file.name} 내용 미리보기"):
                st.text(file_content[:1000])
            st.session_state["messages"].append({
                "role": "system",
                "content": f"다음은 사용자가 업로드한 파일({uploaded_file.name}) 내용입니다:\n\n{file_content}"
            })

    df = pd.DataFrame(file_info_list)

    # 천 단위 구분 + 숫자 우측 정렬
    styled_df = df.style.format({"크기(bytes)": "{:,}"})

    st.sidebar.markdown("### 📋 업로드된 파일 목록")
    st.sidebar.dataframe(styled_df, hide_index=True)


# ----------------------
# 역할 적용/대화 초기화
# ----------------------
def apply_system_prompt(new_prompt: str):
    st.session_state["system_prompt"] = new_prompt.strip() if new_prompt else DEFAULT_SYSTEM_PROMPT
    st.session_state["messages"][0]["content"] = st.session_state["system_prompt"]
    st.toast(f"역할이 '{preset_choice}'로 적용되었습니다.")

if apply_clicked:
    apply_system_prompt(role_input)

if reset_chat_clicked:
    st.session_state["messages"] = [{"role": "system", "content": st.session_state["system_prompt"]}]

# ----------------------
# URL 링크 변환
# ----------------------
def linkify_html(text: str) -> str:
    url_pattern = r'(https?://[^\s]+)'
    return re.sub(url_pattern, r'<a href="\1" target="_blank">\1</a>', text)

# ----------------------
# 메인 채팅 UI
# ----------------------
st.title(f"💬 {PAGE_TITLE}")

for msg in st.session_state["messages"]:
    if msg["role"] in ("user", "assistant"):
        st.chat_message(msg["role"]).write(msg["content"])

if api_key:
    client = OpenAI(api_key=api_key)

if prompt := st.chat_input("메시지를 입력하세요"):
    st.session_state["messages"].append({"role": "user", "content": prompt})
    st.chat_message("user").write(prompt)

    if api_key:
        with st.spinner("🤖 AI가 답변을 생성 중입니다..."):
            stream = client.chat.completions.create(
                model=model,
                messages=st.session_state["messages"],
                temperature=temperature,
                max_tokens=600,
                stream=True
            )
            with st.chat_message("assistant"):
                placeholder = st.empty()
                full_reply = ""
                for chunk in stream:
                    delta = getattr(chunk.choices[0], "delta", None)
                    if delta and getattr(delta, "content", None):
                        full_reply += delta.content
                        placeholder.markdown(linkify_html(full_reply), unsafe_allow_html=True)

            st.session_state["messages"].append({"role": "assistant", "content": full_reply})
    else:
        st.warning("API 키를 입력해주세요.")
