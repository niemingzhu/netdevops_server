import { useNavigate } from 'react-router-dom';
import { Button, Result } from 'antd';

export default function ForbiddenPage() {
  const navigate = useNavigate();
  return (
    <Result
      status="403"
      title="403"
      subTitle="抱歉，您当前账号没有权限访问该页面，请联系管理员授权。"
      extra={
        <Button type="primary" onClick={() => navigate('/dashboard', { replace: true })}>
          返回工作台
        </Button>
      }
    />
  );
}
