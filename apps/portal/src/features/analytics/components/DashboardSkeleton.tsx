import { Card, Col, Row, Skeleton } from "antd";

export function DashboardSkeleton() {
  return (
    <>
      <Row gutter={[16, 16]} className="kpi-row">
        {Array.from({ length: 5 }).map((_, index) => (
          <Col key={index} flex="1 1 190px">
            <Card>
              <Skeleton active paragraph={{ rows: 2 }} />
            </Card>
          </Col>
        ))}
      </Row>
      <Row gutter={[16, 16]} className="dashboard-row">
        {Array.from({ length: 6 }).map((_, index) => (
          <Col key={index} xs={24} xl={12}>
            <Card>
              <Skeleton active />
            </Card>
          </Col>
        ))}
      </Row>
    </>
  );
}
