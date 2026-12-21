import pytest

from prreview.web.config import ENV_VARS, Settings, load_settings


def test_defaults_are_safe_mock_only_and_no_cross_origin():
    s = load_settings({})
    assert s.backend == "mock" and not s.gateway_ready
    assert s.allowed_origins == [] and s.port == 8000
    assert s.max_diff_bytes > 0 and s.max_diff_lines > 0 and s.rate_limit_per_minute > 0 and s.daily_cap > 0


def test_values_are_read_from_the_environment_and_origins_are_split_and_trimmed():
    s = load_settings({"REVIEWER_BACKEND": "gateway", "GATEWAY_URL": "https://gw.example/", "GATEWAY_API_KEY": "k", "DEMO_BEARER_TOKEN": "t",
                       "ALLOWED_ORIGINS": " https://a.example , https://b.example/ ,", "MAX_DIFF_BYTES": "100", "MAX_DIFF_LINES": "5",
                       "RATE_LIMIT_PER_MINUTE": "2", "DAILY_REQUEST_CAP": "7", "PORT": "9001", "TRUST_PROXY": "true", "GATEWAY_TIMEOUT_SECONDS": "12"})
    assert s.gateway_ready and s.gateway_url == "https://gw.example"
    assert s.allowed_origins == ["https://a.example", "https://b.example"]
    assert (s.max_diff_bytes, s.max_diff_lines, s.rate_limit_per_minute, s.daily_cap, s.port, s.trust_proxy, s.gateway_timeout) == (100, 5, 2, 7, 9001, True, 12.0)


@pytest.mark.parametrize("env", [{"REVIEWER_BACKEND": "gateway"}, {"REVIEWER_BACKEND": "gateway", "GATEWAY_URL": "http://x"},
                                 {"GATEWAY_URL": "http://x", "GATEWAY_API_KEY": "k"}])
def test_gateway_is_ready_only_when_backend_url_and_key_are_all_set(env):
    assert not load_settings(env).gateway_ready


@pytest.mark.parametrize("env", [{"ALLOWED_ORIGINS": "*"}, {"REVIEWER_BACKEND": "gpt"}, {"MAX_DIFF_BYTES": "abc"}, {"PORT": "0"}, {"MAX_DIFF_LINES": "-3"},
                                 {"GATEWAY_URL": "ftp://x"}])
def test_bad_values_fail_loudly_at_startup(env):
    with pytest.raises(ValueError):
        load_settings(env)


def test_repr_never_shows_secrets():
    s = load_settings({"GATEWAY_API_KEY": "sekret-value-123", "DEMO_BEARER_TOKEN": "tok-value-456"})
    assert "sekret-value-123" not in repr(s) and "tok-value-456" not in repr(s)
    assert "sekret-value-123" not in str(s.public_view()) and "tok-value-456" not in str(s.public_view())


def test_env_var_list_is_the_single_source_for_docs_and_render_yaml():
    assert {"REVIEWER_BACKEND", "GATEWAY_URL", "GATEWAY_API_KEY", "DEMO_BEARER_TOKEN", "ALLOWED_ORIGINS", "MAX_DIFF_BYTES", "MAX_DIFF_LINES",
            "RATE_LIMIT_PER_MINUTE", "DAILY_REQUEST_CAP", "PORT"} <= set(ENV_VARS)
    assert isinstance(Settings, type)
