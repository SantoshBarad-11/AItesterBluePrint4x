"""Streamlit entry point for the AI Test Case Assistant."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import config_manager  # noqa: E402
from config.config_manager import load_env, mask, save_env, validate_config  # noqa: E402
from jira.jira_client import JiraClient  # noqa: E402
from llm.groq_client import GroqClient  # noqa: E402
from llm.ollama_client import OllamaClient  # noqa: E402
from services.test_case_generator import GenerationServiceError, TestCaseGenerator  # noqa: E402
from utils.logger import get_logger  # noqa: E402

logger = get_logger("app")

st.set_page_config(page_title="AI Test Case Assistant", page_icon="🧪", layout="wide")


@st.cache_resource(show_spinner=False)
def get_config():
    return load_env()


def reset_service() -> None:
    """Clear cached resources so a new config is picked up."""
    get_config.clear()
    st.session_state["service"] = None


def get_service() -> TestCaseGenerator:
    service = st.session_state.get("service")
    if service is None:
        service = TestCaseGenerator(get_config())
        st.session_state["service"] = service
    return service


def ensure_chat_state() -> None:
    if "messages" not in st.session_state:
        st.session_state["messages"] = []
    if "last_result" not in st.session_state:
        st.session_state["last_result"] = None
    if "provider_choice" not in st.session_state:
        st.session_state["provider_choice"] = "Auto"


def _run_generation(user_text: str, count: int) -> None:
    st.session_state["messages"].append({"role": "user", "content": user_text})
    provider = st.session_state.get("provider_choice", "Auto")
    preferred = None if provider == "Auto" else provider.lower()

    with st.spinner("Fetching Jira issue and generating test cases..."):
        try:
            result = get_service().generate(user_text, count, preferred=preferred)
        except GenerationServiceError as exc:
            st.session_state["messages"].append({"role": "assistant", "content": f"⚠️ {exc}"})
            st.session_state["last_result"] = None
            return

    st.session_state["last_result"] = result
    st.session_state["messages"].append(
        {
            "role": "assistant",
            "content": result.content,
            "provider": result.provider.value,
            "model": result.model,
        }
    )


def _render_message(message: dict) -> None:
    role = message["role"]
    content = message["content"]
    if role == "user":
        st.markdown(
            f'<div style="text-align:right;background:#e3f2fd;padding:10px 14px;'
            f'border-radius:12px;margin:6px 0;max-width:80%;margin-left:auto;">{content}</div>',
            unsafe_allow_html=True,
        )
    else:
        provider = message.get("provider")
        model = message.get("model")
        header = f"**AI** · {provider} / {model}  \n" if provider else "**AI**  \n"
        st.markdown(
            f'<div style="background:#f1f3f4;padding:10px 14px;border-radius:12px;'
            f'margin:6px 0;max-width:85%;">{header}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(content)


def page_assistant() -> None:
    st.title("🤖 AI Test Case Assistant")
    st.caption("Ask in natural language, e.g. *\"Create test cases for Jira VWO-49\"*")

    ensure_chat_state()

    col_controls, col_count = st.columns([3, 1])
    with col_controls:
        provider_choice = st.selectbox(
            "LLM Provider",
            ["Auto", "Ollama", "Groq"],
            index=["Auto", "Ollama", "Groq"].index(
                st.session_state.get("provider_choice", "Auto")
            )
            if st.session_state.get("provider_choice") in ["Auto", "Ollama", "Groq"]
            else 0,
            key="provider_select",
        )
        st.session_state["provider_choice"] = provider_choice
    with col_count:
        count = st.number_input("Number of test cases", min_value=1, max_value=50, value=10)

    chat_container = st.container(height=480)
    with chat_container:
        if not st.session_state["messages"]:
            st.info("👋 Enter a request below to generate test cases from a Jira issue.")
        for message in st.session_state["messages"]:
            _render_message(message)

    with st.container():
        user_input = st.text_input(
            "Your request",
            placeholder='e.g. "Create test cases for Jira VWO-49"',
            label_visibility="collapsed",
        )
        col_send, col_chip, col_clear = st.columns([1, 1, 1])
        with col_send:
            send_clicked = st.button("Send", type="primary", use_container_width=True)
        with col_chip:
            chip_clicked = st.button("⚡ create tc for vwo-49", use_container_width=True)
        with col_clear:
            clear_clicked = st.button("Clear", use_container_width=True)

        if send_clicked:
            if user_input.strip():
                _run_generation(user_input.strip(), int(count))
                st.rerun()
            else:
                st.warning("Please enter a request, e.g. 'Create test cases for Jira VWO-49'.")

        if chip_clicked:
            _run_generation("create tc for vwo-49", int(count))
            st.rerun()

        if clear_clicked:
            st.session_state["messages"] = []
            st.session_state["last_result"] = None
            st.rerun()

    last_result = st.session_state.get("last_result")
    if last_result is not None:
        st.markdown("---")
        st.markdown(
            f"**Generated {last_result.jira_key}** · {last_result.provider.value} / {last_result.model} "
            f"· {last_result.generated_at:%Y-%m-%d %H:%M}"
        )
        col_copy, col_download = st.columns(2)
        with col_copy:
            if st.button("📋 Copy to clipboard"):
                st.code(last_result.content, language="markdown")
                st.toast("Copied! (Streamlit copies on selection)")
        with col_download:
            st.download_button(
                "⬇️ Download test cases",
                data=last_result.content,
                file_name=f"test_cases_{last_result.jira_key}.md",
                mime="text/markdown",
                use_container_width=True,
            )


def page_settings() -> None:
    st.title("⚙️ Settings")
    st.caption("Configuration is stored locally in the `.env` file. Secrets are never logged.")

    cfg = get_config()

    if "show_secrets" not in st.session_state:
        st.session_state["show_secrets"] = False

    show_secrets = st.toggle("Show secret values", value=st.session_state["show_secrets"])
    st.session_state["show_secrets"] = show_secrets

    st.subheader("Jira")
    jira_url = st.text_input("Jira URL", value=cfg.jira_url, placeholder="https://your-company.atlassian.net")
    jira_email = st.text_input("Jira Email", value=cfg.jira_email, placeholder="user@company.com")
    jira_token = st.text_input(
        "Jira API Token",
        value=cfg.jira_api_token if show_secrets else "",
        type="default" if show_secrets else "password",
        placeholder="token" if not show_secrets else "your token",
        help="Never displayed in plain text unless 'Show secret values' is enabled.",
    )

    st.subheader("Ollama (local)")
    ollama_url = st.text_input("Ollama Base URL", value=cfg.ollama_base_url, placeholder="http://localhost:11434")
    ollama_model = st.text_input("Ollama Model", value=cfg.ollama_model, placeholder="gemma3:1b")

    st.subheader("Groq (optional fallback)")
    groq_key = st.text_input(
        "Groq API Key",
        value=cfg.groq_api_key if show_secrets else "",
        type="default" if show_secrets else "password",
        placeholder="gsk_..." if not show_secrets else "your key",
    )
    groq_model = st.text_input("Groq Model", value=cfg.groq_model, placeholder="llama-3.3-70b-versatile")

    st.subheader("Application")
    preferred = st.selectbox(
        "Preferred LLM Provider",
        ["ollama", "groq"],
        index=0 if cfg.preferred_provider == "ollama" else 1,
    )
    template_folder = st.text_input("Template Folder", value=cfg.template_folder, placeholder="../Templates")

    col_save, col_test_jira, col_test_ollama, col_test_groq = st.columns(4)
    with col_save:
        saved = st.button("💾 Save Configuration", type="primary", use_container_width=True)
    with col_test_jira:
        test_jira = st.button("Test Jira Connection", use_container_width=True)
    with col_test_ollama:
        test_ollama = st.button("Test Ollama Connection", use_container_width=True)
    with col_test_groq:
        test_groq = st.button("Test Groq Connection", use_container_width=True)

    if saved:
        save_env(
            {
                "jira_url": jira_url,
                "jira_email": jira_email,
                "jira_api_token": jira_token,
                "ollama_base_url": ollama_url,
                "ollama_model": ollama_model,
                "groq_api_key": groq_key,
                "groq_model": groq_model,
                "preferred_provider": preferred,
                "template_folder": template_folder,
            }
        )
        reset_service()
        st.success("Configuration saved to .env")
        st.rerun()

    if test_jira:
        problems = validate_config(get_config())
        if problems:
            st.error("Configuration is incomplete:\n- " + "\n- ".join(problems))
        else:
            ok, message = JiraClient(cfg.jira_url, cfg.jira_email, cfg.jira_api_token).test_connection()
            if ok:
                st.success(message)
            else:
                st.error(message)

    if test_ollama:
        ok = OllamaClient(cfg.ollama_base_url, cfg.ollama_model).is_available()
        if ok:
            st.success(f"Ollama is available at {cfg.ollama_base_url} (model {cfg.ollama_model}).")
        else:
            st.error(
                "Ollama is unavailable.\n"
                "Verify that Ollama is running, or select Groq as the LLM provider."
            )

    if test_groq:
        ok = GroqClient(cfg.groq_api_key, cfg.groq_model).is_available()
        if ok:
            st.success(f"Groq is available (model {cfg.groq_model}).")
        else:
            st.error("Groq is unavailable. Verify the Groq API Key in Settings.")


def main() -> None:
    pages = [
        st.Page(page_assistant, title="AI Test Assistant", icon="🤖", default=True),
        st.Page(page_settings, title="Settings", icon="⚙️"),
    ]
    navigation = st.navigation(pages)
    navigation.run()


if __name__ == "__main__":
    main()
