import { lazy, Suspense, useState } from 'react';
import type { ReactNode } from 'react';
import {
  Button,
  Form,
  Input,
  InputNumber,
  Layout,
  Menu,
  message,
  Modal,
  Select,
  Space,
  Spin,
  Tag,
  Typography,
} from 'antd';
import type { MenuProps } from 'antd';
import {
  DashboardOutlined,
  UploadOutlined,
  FileTextOutlined,
  LineChartOutlined,
  MessageOutlined,
  ApartmentOutlined,
  AuditOutlined,
  UserOutlined,
  UserAddOutlined,
} from '@ant-design/icons';
import { ProfileProvider, useProfiles } from './context/ProfileContext';
import { upsertProfile } from './api';
import type { FamilyMemberCreatePayload } from './types/api';

const Dashboard = lazy(() => import('./pages/Dashboard'));
const Upload = lazy(() => import('./pages/Upload'));
const Reports = lazy(() => import('./pages/Reports'));
const Metrics = lazy(() => import('./pages/Metrics'));
const Chat = lazy(() => import('./pages/Chat'));
const KnowledgeGraph = lazy(() => import('./pages/KnowledgeGraph'));
const AuditAndTasks = lazy(() => import('./pages/AuditAndTasks'));

const { Sider, Header, Content } = Layout;

type NavKey = 'dashboard' | 'upload' | 'reports' | 'metrics' | 'chat' | 'kg' | 'audit';

interface NavItem {
  key: NavKey;
  label: string;
  icon: ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  { key: 'dashboard', label: '健康驾驶舱', icon: <DashboardOutlined /> },
  { key: 'upload', label: '报告上传', icon: <UploadOutlined /> },
  { key: 'reports', label: '报告列表', icon: <FileTextOutlined /> },
  { key: 'metrics', label: '指标分析', icon: <LineChartOutlined /> },
  { key: 'chat', label: '智能问答', icon: <MessageOutlined /> },
  { key: 'kg', label: '知识图谱', icon: <ApartmentOutlined /> },
  { key: 'audit', label: '审计与任务', icon: <AuditOutlined /> },
];

function AppShell() {
  const [page, setPage] = useState<NavKey>('dashboard');
  const [addOpen, setAddOpen] = useState(false);
  const [savingMember, setSavingMember] = useState(false);
  const [form] = Form.useForm<FamilyMemberCreatePayload>();
  const { profiles, activeMemberId, setActiveMemberId, refreshProfiles, loading } = useProfiles();

  const current = NAV_ITEMS.find((i) => i.key === page);

  const handleMenuClick: MenuProps['onClick'] = ({ key }) => {
    setPage(key as NavKey);
  };

  const handleCreateMember = async () => {
    const values = await form.validateFields().catch(() => null);
    if (!values) return;
    setSavingMember(true);
    try {
      const created = await upsertProfile(values);
      message.success(`已保存成员档案：${created.name}`);
      setAddOpen(false);
      form.resetFields();
      await refreshProfiles(created.member_id);
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingMember(false);
    }
  };

  const renderPage = () => {
    switch (page) {
      case 'dashboard':
        return <Dashboard />;
      case 'upload':
        return <Upload />;
      case 'reports':
        return <Reports />;
      case 'metrics':
        return <Metrics />;
      case 'chat':
        return <Chat />;
      case 'kg':
        return <KnowledgeGraph />;
      case 'audit':
        return <AuditAndTasks />;
      default:
        return <Dashboard />;
    }
  };

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider width={220} theme="light" style={{ borderRight: '1px solid #eef0f4' }}>
        <div className="brand">
          <span className="brand-logo">💙</span>
          <div>
            <div className="brand-name">健康流</div>
            <div className="brand-sub">Local-First Health OS</div>
          </div>
        </div>
        <Menu
          mode="inline"
          selectedKeys={[page]}
          onClick={handleMenuClick}
          items={NAV_ITEMS.map(({ key, label, icon }) => ({ key, label, icon }))}
          style={{ borderInlineEnd: 'none' }}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            padding: '0 24px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            borderBottom: '1px solid #eef0f4',
          }}
        >
          <Typography.Title level={4} style={{ margin: 0 }}>
            {current?.label}
          </Typography.Title>
          <Space size="middle">
            <Space size="small">
              <UserOutlined style={{ color: '#1677ff' }} />
              <Select
                style={{ width: 210 }}
                placeholder="选择家庭成员档案"
                loading={loading}
                value={activeMemberId || undefined}
                onChange={(val) => setActiveMemberId(val)}
                options={profiles.map((p) => ({
                  value: p.member_id,
                  label: `${p.name}（${p.relation} · ${p.report_count}份）`,
                }))}
                notFoundContent="暂无成员，可一键导入示例或新建"
              />
              <Button size="small" icon={<UserAddOutlined />} onClick={() => setAddOpen(true)}>
                新建成员
              </Button>
            </Space>
            <Tag color="green" style={{ marginRight: 0 }}>Local-First · MCP Ready</Tag>
          </Space>
        </Header>
        <Content style={{ padding: 24 }}>
          <Suspense
            fallback={
              <div style={{ display: 'flex', justifyContent: 'center', padding: 64 }}>
                <Spin size="large" />
              </div>
            }
          >
            {renderPage()}
          </Suspense>
        </Content>
      </Layout>

      <Modal
        title="新建 / 更新家庭成员档案"
        open={addOpen}
        confirmLoading={savingMember}
        onOk={() => void handleCreateMember()}
        onCancel={() => setAddOpen(false)}
        okText="保存"
        cancelText="取消"
      >
        <Form form={form} layout="vertical" initialValues={{ relation: '本人' }}>
          <Form.Item
            name="member_id"
            label="成员 ID（兼容患者编号）"
            rules={[{ required: true, message: '请输入成员 ID，例如 me / dad / P001' }]}
          >
            <Input placeholder="例如 me、dad、mom 或 P001" />
          </Form.Item>
          <Form.Item name="name" label="显示名称" rules={[{ required: true, message: '请输入显示名称' }]}>
            <Input placeholder="例如 本人、爸爸、妈妈" />
          </Form.Item>
          <Form.Item name="relation" label="家庭关系">
            <Select
              options={['本人', '父亲', '母亲', '配偶', '子女', '其他'].map((r) => ({ label: r, value: r }))}
            />
          </Form.Item>
          <Space style={{ width: '100%' }} size="middle">
            <Form.Item name="sex" label="性别" style={{ width: 140 }}>
              <Select allowClear options={[{ label: '男', value: '男' }, { label: '女', value: '女' }]} />
            </Form.Item>
            <Form.Item name="birth_year" label="出生年份" style={{ width: 160 }}>
              <InputNumber min={1900} max={2026} placeholder="例如 1992" style={{ width: '100%' }} />
            </Form.Item>
          </Space>
          <Form.Item name="notes" label="备注（可选）">
            <Input.TextArea rows={2} placeholder="过敏史、既往关注点等" />
          </Form.Item>
        </Form>
      </Modal>
    </Layout>
  );
}

export default function App() {
  return (
    <ProfileProvider>
      <AppShell />
    </ProfileProvider>
  );
}
