import { Card, Empty, Tag, Typography } from 'antd';

interface ModulePlaceholderProps {
  title: string;
  description: string;
  apiEndpoint?: string;
}

export function ModulePlaceholder({ title, description, apiEndpoint }: ModulePlaceholderProps) {
  return (
    <Card
      title={title}
      extra={apiEndpoint ? <Tag color="processing">{apiEndpoint}</Tag> : null}
    >
      <Empty
        description={
          <div>
            <Typography.Paragraph style={{ marginBottom: 4 }}>{description}</Typography.Paragraph>
            <Typography.Text type="secondary">
              前端骨架与权限路由已就绪，下一阶段将接入完整业务交互与表格组件。
            </Typography.Text>
          </div>
        }
      />
    </Card>
  );
}
