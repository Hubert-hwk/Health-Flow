import { useState } from 'react';
import type { ReactNode } from 'react';
import { Layout, Menu, Typography, Tag } from 'antd';
import type { MenuProps } from 'antd';
import {
  DashboardOutlined,
  UploadOutlined,
  FileTextOutlined,
  LineChartOutlined,
  MessageOutlined,
  ApartmentOutlined,
} from '@ant-design/icons';
import Dashboard from './pages/Dashboard';
import Upload from './pages/Upload';
import Reports from './pages/Reports';
import Metrics from './pages/Metrics';
import Chat from './pages/Chat';
import KnowledgeGraph from './pages/KnowledgeGraph';

const { Sider, Header, Content } = Layout;

type NavKey = 'dashboard' | 'upload' | 'reports' | 'metrics' | 'chat' | 'kg';

interface NavItem {
  key: NavKey;
  label: string;
  icon: ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  { key: 'dashboard', label: '首页 / 概览', icon: <DashboardOutlined /> },
  { key: 'upload', label: '报告上传', icon: <UploadOutlined /> },
  { key: 'reports', label: '报告列表', icon: <FileTextOutlined /> },
  { key: 'metrics', label: '指标分析', icon: <LineChartOutlined /> },
  { key: 'chat', label: '智能问答', icon: <MessageOutlined /> },
  { key: 'kg', label: '知识图谱', icon: <ApartmentOutlined /> },
];

export default function App() {
  const [page, setPage] = useState<NavKey>('dashboard');
  const current = NAV_ITEMS.find((i) => i.key === page);

  const handleMenuClick: MenuProps['onClick'] = ({ key }) => {
    setPage(key as NavKey);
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
            <div className="brand-sub">HealthFlow</div>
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
          <Tag color="blue" style={{ marginRight: 0 }}>后端服务：localhost:8080</Tag>
        </Header>
        <Content style={{ padding: 24 }}>{renderPage()}</Content>
      </Layout>
    </Layout>
  );
}
