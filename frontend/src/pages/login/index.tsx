import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Button, Checkbox, Form, Input, Spin, Tooltip, Typography, message } from 'antd';
import {
  AuditOutlined,
  CloudServerOutlined,
  ClusterOutlined,
  FileExcelOutlined,
  LockOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  SafetyOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { authApi } from '@/api/auth';
import { useAuthStore } from '@/stores/useAuthStore';
import type { CaptchaResponse } from '@/types/auth';
import './login.css';

const REMEMBERED_USERNAME_KEY = 'netops-remembered-username';

interface LoginFormValues {
  username: string;
  password: string;
  captcha_code: string;
  remember: boolean;
}

const HERO_FEATURES = [
  {
    icon: <CloudServerOutlined style={{ color: '#38bdf8' }} />,
    title: '多厂商统一资产台账',
    desc: '覆盖 Huawei / H3C / Cisco / Ruijie，支持 13 维组合检索与白名单安全排序。',
  },
  {
    icon: <SafetyCertificateOutlined style={{ color: '#34d399' }} />,
    title: 'Fernet 加密凭据隔离',
    desc: 'SSH / Enable / SNMP 凭据独立加密落库，API 与界面全链路脱敏展示。',
  },
  {
    icon: <AuditOutlined style={{ color: '#a78bfa' }} />,
    title: '字段级 Diff 审计追溯',
    desc: '乐观锁并发防覆盖，自动记录每次资产变更前后快照与操作审计日志。',
  },
  {
    icon: <FileExcelOutlined style={{ color: '#fbbf24' }} />,
    title: 'Excel 两阶段安全导入',
    desc: '预检零落库校验、三策略冲突处理与防公式注入流式报表导出。',
  },
];

export default function LoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [form] = Form.useForm<LoginFormValues>();

  const setTokens = useAuthStore((s) => s.setTokens);
  const setUser = useAuthStore((s) => s.setUser);

  const [loading, setLoading] = useState(false);
  const [captcha, setCaptcha] = useState<CaptchaResponse | null>(null);
  const [captchaLoading, setCaptchaLoading] = useState(false);

  const loadCaptcha = useCallback(async (clearInput = false) => {
    setCaptchaLoading(true);
    try {
      const data = await authApi.getCaptcha();
      setCaptcha(data);
      if (clearInput) {
        form.setFieldValue('captcha_code', '');
      }
    } catch {
      setCaptcha(null);
    } finally {
      setCaptchaLoading(false);
    }
  }, [form]);

  useEffect(() => {
    void loadCaptcha(false);
  }, [loadCaptcha]);

  const savedUsername = localStorage.getItem(REMEMBERED_USERNAME_KEY) || '';

  const onFinish = async (values: LoginFormValues) => {
    if (!captcha?.captcha_id) {
      message.warning('验证码尚未加载完成，请先刷新验证码');
      void loadCaptcha(true);
      return;
    }

    setLoading(true);
    try {
      const tokens = await authApi.login({
        username: values.username.trim(),
        password: values.password,
        captcha_id: captcha.captcha_id,
        captcha_code: values.captcha_code.trim(),
      });

      if (values.remember) {
        localStorage.setItem(REMEMBERED_USERNAME_KEY, values.username.trim());
      } else {
        localStorage.removeItem(REMEMBERED_USERNAME_KEY);
      }

      setTokens(tokens);
      const profile = await authApi.getMe();
      setUser(profile);
      message.success(`欢迎回来，${profile.real_name}`);
      const redirect = searchParams.get('redirect') || '/dashboard';
      navigate(redirect, { replace: true });
    } catch {
      // 验证码为一次性消费，登录失败后自动刷新并清空输入框
      void loadCaptcha(true);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      {/* 左侧品牌视觉与动态网络拓扑背景 */}
      <section className="login-hero">
        <div className="login-hero-grid" />

        <svg
          className="login-hero-topology"
          viewBox="0 0 800 900"
          fill="none"
          preserveAspectRatio="xMidYMid slice"
        >
          <defs>
            <linearGradient id="linkGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.65" />
              <stop offset="100%" stopColor="#3b82f6" stopOpacity="0.15" />
            </linearGradient>
          </defs>
          <g stroke="url(#linkGrad)" strokeWidth="1.2">
            <line x1="120" y1="180" x2="360" y2="260" />
            <line x1="360" y1="260" x2="640" y2="160" />
            <line x1="360" y1="260" x2="540" y2="470" />
            <line x1="120" y1="180" x2="210" y2="510" />
            <line x1="210" y1="510" x2="540" y2="470" />
            <line x1="540" y1="470" x2="700" y2="680" />
            <line x1="210" y1="510" x2="380" y2="740" />
            <line x1="380" y1="740" x2="700" y2="680" />
            <line x1="640" y1="160" x2="720" y2="390" />
            <line x1="540" y1="470" x2="720" y2="390" />
          </g>
          <g>
            <circle cx="360" cy="260" r="16" fill="#38bdf8" fillOpacity="0.14" className="login-node-pulse" />
            <circle cx="360" cy="260" r="5" fill="#7dd3fc" />

            <circle cx="540" cy="470" r="20" fill="#3b82f6" fillOpacity="0.16" className="login-node-pulse-delay" />
            <circle cx="540" cy="470" r="6" fill="#60a5fa" />

            <circle cx="210" cy="510" r="14" fill="#22d3ee" fillOpacity="0.14" className="login-node-pulse" />
            <circle cx="210" cy="510" r="4.5" fill="#67e8f9" />

            <circle cx="640" cy="160" r="12" fill="#818cf8" fillOpacity="0.16" className="login-node-pulse-delay" />
            <circle cx="640" cy="160" r="4" fill="#a5b4fc" />

            <circle cx="120" cy="180" r="4" fill="#93c5fd" />
            <circle cx="720" cy="390" r="4" fill="#7dd3fc" />
            <circle cx="380" cy="740" r="4.5" fill="#60a5fa" />
            <circle cx="700" cy="680" r="5" fill="#38bdf8" />
          </g>
        </svg>

        <div className="login-hero-header">
          <div className="login-brand-icon">
            <ClusterOutlined />
          </div>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span style={{ fontSize: 18, fontWeight: 700, letterSpacing: 0.4 }}>
                NetOps 资产管理
              </span>
              <span className="login-brand-badge">Enterprise</span>
            </div>
            <div style={{ fontSize: 12, color: 'rgba(203, 213, 225, 0.72)' }}>
              Network Operations Asset Management Platform
            </div>
          </div>
        </div>

        <div className="login-hero-content">
          <h1 className="login-hero-title">
            企业级网络设备资产
            <br />
            全生命周期运维中枢
          </h1>
          <p className="login-hero-subtitle">
            集中管控核心交换机、路由器、防火墙与无线设备台账，打通资产盘点、凭据隔离、变更追踪与权限审计闭环。
          </p>

          <div className="login-feature-grid">
            {HERO_FEATURES.map((item) => (
              <div className="login-feature-card" key={item.title}>
                <div className="login-feature-title">
                  {item.icon}
                  <span>{item.title}</span>
                </div>
                <div className="login-feature-desc">{item.desc}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="login-hero-footer">
          <span>双 Token 鉴权 · RBAC 细粒度权限 · 全链路审计</span>
          <span>Version v1.0.0</span>
        </div>
      </section>

      {/* 右侧浅色科技风登录表单区 */}
      <section className="login-panel">
        <div className="login-card">
          <div className="login-mobile-brand">
            <div className="login-brand-icon" style={{ width: 36, height: 36, fontSize: 18 }}>
              <ClusterOutlined />
            </div>
            <Typography.Title level={4} style={{ margin: 0 }}>
              NetOps 资产管理
            </Typography.Title>
          </div>

          <Typography.Title level={3} className="login-card-title">
            欢迎登录
          </Typography.Title>
          <span className="login-card-subtitle">
            请使用您的企业运维账号并通过图形验证码完成身份认证
          </span>

          <Form<LoginFormValues>
            form={form}
            name="login-form"
            layout="vertical"
            size="large"
            onFinish={onFinish}
            initialValues={{
              username: savedUsername,
              remember: Boolean(savedUsername),
            }}
          >
            <Form.Item
              name="username"
              label="登录账号"
              rules={[{ required: true, message: '请输入登录账号' }]}
            >
              <Input
                prefix={<UserOutlined style={{ color: '#94a3b8' }} />}
                placeholder="请输入企业账号"
                autoComplete="username"
              />
            </Form.Item>

            <Form.Item
              name="password"
              label="登录密码"
              rules={[{ required: true, message: '请输入登录密码' }]}
            >
              <Input.Password
                prefix={<LockOutlined style={{ color: '#94a3b8' }} />}
                placeholder="请输入登录密码"
                autoComplete="current-password"
              />
            </Form.Item>

            <Form.Item
              label="图形验证码"
              required
              style={{ marginBottom: 18 }}
            >
              <div className="login-captcha-row">
                <Form.Item
                  name="captcha_code"
                  noStyle
                  rules={[
                    { required: true, message: '请输入右侧图形验证码' },
                    { len: 4, message: '请输入 4 位验证码' },
                  ]}
                >
                  <Input
                    prefix={<SafetyOutlined style={{ color: '#94a3b8' }} />}
                    placeholder="4 位验证码（不区分大小写）"
                    maxLength={4}
                    autoComplete="off"
                    style={{ flex: 1, textTransform: 'uppercase' }}
                  />
                </Form.Item>

                <Tooltip title="看不清？点击刷新验证码">
                  <div
                    className="login-captcha-box"
                    role="button"
                    tabIndex={0}
                    onClick={() => void loadCaptcha(true)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        void loadCaptcha(true);
                      }
                    }}
                  >
                    {captchaLoading ? (
                      <Spin size="small" />
                    ) : captcha?.image_data ? (
                      <>
                        <img src={captcha.image_data} alt="登录图形验证码" />
                        <div className="login-captcha-mask">
                          <ReloadOutlined />
                          <span>换一张</span>
                        </div>
                      </>
                    ) : (
                      <span style={{ fontSize: 12, color: '#64748b' }}>
                        <ReloadOutlined /> 点击重试
                      </span>
                    )}
                  </div>
                </Tooltip>
              </div>
            </Form.Item>

            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                marginBottom: 22,
              }}
            >
              <Form.Item name="remember" valuePropName="checked" noStyle>
                <Checkbox>记住登录账号</Checkbox>
              </Form.Item>
              <Tooltip title="请联系网络管理员在「用户管理」中为您重置密码">
                <Typography.Text type="secondary" style={{ fontSize: 13, cursor: 'help' }}>
                  忘记密码？
                </Typography.Text>
              </Tooltip>
            </div>

            <Form.Item style={{ marginBottom: 0 }}>
              <Button
                type="primary"
                htmlType="submit"
                loading={loading}
                block
                className="login-submit-btn"
              >
                安全登录
              </Button>
            </Form.Item>
          </Form>

          <div className="login-security-bar">
            <SafetyCertificateOutlined style={{ color: '#1677ff', fontSize: 14 }} />
            <span>已启用一次性图形验证码防爆破与登录审计追踪</span>
          </div>
        </div>

        <div className="login-panel-footer">
          © 2026 NetOps Asset Management · Enterprise v1.0.0
        </div>
      </section>
    </div>
  );
}
