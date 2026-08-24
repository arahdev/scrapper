import { FormEvent, useEffect, useState } from "react";
import { DeleteOutlined, EditOutlined, InfoCircleOutlined, ReloadOutlined } from "@ant-design/icons";
import { Alert, Avatar, Button, Card, Col, Form, Input, InputNumber, Modal, Row, Select, Space, Switch, Table, Tag, Tooltip, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  createPlatformTargetAccount,
  deletePlatformTargetAccount,
  syncPlatformTargetAccountProfiles,
  updatePlatformTargetAccount,
  type ExtractionConfig,
  type PlatformName,
  type SocialAccount,
  type SocialTargetAccount,
  type SocialTargetCommentsCrawlMode,
  type SocialTargetGeoContext,
  type SocialTargetAccountProfileSyncResponse,
  type SocialTargetAccountType,
} from "../../../lib/api";
import { extractionConfigOptionLabel } from "../../../lib/app-helpers";
import { buildApiUrl } from "../../../lib/api/client";

const { Text, Title } = Typography;

const ACCOUNT_TYPE_OPTIONS: Array<{
  label: string;
  value: SocialTargetAccountType;
}> = [
  { label: "MEDIA", value: "MEDIA" },
  { label: "GOVERNMENT", value: "GOVERNMENT" },
  { label: "POLITICIAN", value: "POLITICIAN" },
  { label: "PUBLIC_FIGURE", value: "PUBLIC_FIGURE" },
  { label: "BRAND", value: "BRAND" },
  { label: "COMPANY", value: "COMPANY" },
  { label: "ORGANIZATION", value: "ORGANIZATION" },
  { label: "COMMUNITY", value: "COMMUNITY" },
  { label: "ACADEMIC", value: "ACADEMIC" },
  { label: "INFLUENCER", value: "INFLUENCER" },
  { label: "NGO", value: "NGO" },
];
const COMMENT_CRAWL_MODE_OPTIONS: Array<{
  label: string;
  value: SocialTargetCommentsCrawlMode;
}> = [
  { label: "All posts", value: "ALL" },
  { label: "Only posts with minimum comments", value: "MIN_COMMENT_COUNT" },
];
const DEFAULT_COMMENTS_MIN_COUNT = 500;

function buildGeoContext(values: {
  city?: string | null;
  province?: string | null;
  country?: string | null;
}): SocialTargetGeoContext | null {
  const city = values.city?.trim();
  const province = values.province?.trim();
  const country = values.country?.trim();
  if (!city && !province) {
    return null;
  }
  return {
    ...(city ? { city } : {}),
    ...(province ? { province } : {}),
    ...(country ? { country } : {}),
  };
}

function formatGeoContext(value?: SocialTargetGeoContext | null) {
  if (!value) {
    return "";
  }
  return [value.city, value.regency, value.province, value.country]
    .map((part) => part?.trim())
    .filter(Boolean)
    .join(", ");
}

function TargetProfileAvatar({ target }: { target: SocialTargetAccount }) {
  const [imageIndex, setImageIndex] = useState(0);
  const source = (target.label || target.username || "?").trim();
  const fallback = source.slice(0, 2).toUpperCase();
  const profilePictureUrl = target.profile_picture_url || "";
  const isRemoteImageUrl = /^https?:\/\//i.test(profilePictureUrl);
  const proxyUrl = profilePictureUrl
    ? buildApiUrl(
        `/public/social-target-accounts/profile-image?url=${encodeURIComponent(profilePictureUrl)}`,
      )
    : null;
  const imageCandidates = [isRemoteImageUrl ? profilePictureUrl : null, proxyUrl].filter(
    (value): value is string => Boolean(value),
  );
  const imageUrl = imageCandidates[imageIndex];

  useEffect(() => {
    setImageIndex(0);
  }, [target.profile_picture_url]);

  return (
    <Avatar
      size={56}
      shape="square"
      src={imageUrl}
      onError={() => {
        if (imageIndex + 1 < imageCandidates.length) {
          setImageIndex((current) => current + 1);
          return false;
        }
        return true;
      }}
      className="target-profile-avatar"
    >
      {fallback}
    </Avatar>
  );
}

type PlatformTargetAccountsPageProps = {
  platform: PlatformName;
  accounts: SocialAccount[];
  extractionConfigs: ExtractionConfig[];
  selectedAccountId: string;
  targets: SocialTargetAccount[];
  onSelectAccount: (accountId: string) => Promise<void>;
  onRefreshTargets: () => Promise<void>;
};

export default function PlatformTargetAccountsPage({
  platform,
  accounts,
  extractionConfigs,
  selectedAccountId,
  targets,
  onSelectAccount,
  onRefreshTargets,
}: PlatformTargetAccountsPageProps) {
  const [label, setLabel] = useState("");
  const [username, setUsername] = useState("");
  const [accountType, setAccountType] = useState<SocialTargetAccountType | undefined>();
  const [commentsEnabled, setCommentsEnabled] = useState(true);
  const [commentsCrawlMode, setCommentsCrawlMode] = useState<SocialTargetCommentsCrawlMode>("MIN_COMMENT_COUNT");
  const [commentsMinCount, setCommentsMinCount] = useState(DEFAULT_COMMENTS_MIN_COUNT);
  const [geoCity, setGeoCity] = useState("");
  const [geoProvince, setGeoProvince] = useState("");
  const [geoCountry, setGeoCountry] = useState("Indonesia");
  const [status, setStatus] = useState("Daftarkan target account untuk platform aktif.");
  const [busy, setBusy] = useState(false);
  const [editingTarget, setEditingTarget] = useState<SocialTargetAccount | null>(null);
  const [selectedSyncTargetIds, setSelectedSyncTargetIds] = useState<number[]>([]);
  const [selectedProfileConfigId, setSelectedProfileConfigId] = useState<string>("");
  const [syncSummary, setSyncSummary] = useState<SocialTargetAccountProfileSyncResponse | null>(null);
  const [editForm] = Form.useForm<{
    label: string;
    username: string;
    account_type: SocialTargetAccountType;
    is_active: boolean;
    comments_enabled: boolean;
    comments_crawl_mode: SocialTargetCommentsCrawlMode;
    comments_min_count: number | null;
    geo_city: string | null;
    geo_province: string | null;
    geo_country: string | null;
  }>();
  const editCommentsEnabled = Form.useWatch("comments_enabled", editForm);
  const editCommentsCrawlMode = Form.useWatch("comments_crawl_mode", editForm);
  const profileConfigs = extractionConfigs.filter((config) => config.extraction_mode === "profile");
  const selectableTargets = targets.filter((target) => target.is_active !== false);

  async function handleCreateTarget(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!username.trim()) {
      setStatus("Username target wajib diisi.");
      return;
    }
    if (!accountType) {
      setStatus("Pilih account type target.");
      return;
    }
    setBusy(true);
    setStatus("Menyimpan target account...");
    try {
      await createPlatformTargetAccount(
        platform,
        label,
        username,
        accountType,
        commentsEnabled,
        commentsCrawlMode,
        commentsCrawlMode === "MIN_COMMENT_COUNT" ? commentsMinCount : null,
        buildGeoContext({ city: geoCity, province: geoProvince, country: geoCountry }),
      );
      await onRefreshTargets();
      setLabel("");
      setUsername("");
      setAccountType(undefined);
      setCommentsEnabled(true);
      setCommentsCrawlMode("MIN_COMMENT_COUNT");
      setCommentsMinCount(DEFAULT_COMMENTS_MIN_COUNT);
      setGeoCity("");
      setGeoProvince("");
      setGeoCountry("Indonesia");
      setStatus("Target account berhasil ditambahkan.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteTarget(targetAccountId: number) {
    setBusy(true);
    setStatus("Menghapus target account...");
    try {
      await deletePlatformTargetAccount(platform, targetAccountId);
      await onRefreshTargets();
      setStatus("Target account dihapus.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function handleSyncProfiles() {
    if (!selectedAccountId) {
      setStatus("Pilih social account terlebih dahulu.");
      return;
    }
    if (!selectedProfileConfigId) {
      setStatus("Pilih stage config profile.");
      return;
    }
    if (selectedSyncTargetIds.length === 0) {
      setStatus("Pilih minimal satu target account.");
      return;
    }

    setBusy(true);
    setSyncSummary(null);
    setStatus("Menjalankan sync profile target...");
    try {
      await onSelectAccount(selectedAccountId);
      const result = await syncPlatformTargetAccountProfiles(platform, {
        account_id: selectedAccountId,
        extraction_config_id: selectedProfileConfigId,
        target_account_ids: selectedSyncTargetIds,
      });
      setSyncSummary(result);
      await onRefreshTargets();
      setStatus(
        `Sync profile selesai. ${result.synced_count} berhasil, ${result.failed_count} gagal.`,
      );
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  function openEditModal(target: SocialTargetAccount) {
    setEditingTarget(target);
    editForm.setFieldsValue({
      label: target.label,
      username: target.username,
      account_type: target.account_type || "PUBLIC_FIGURE",
      is_active: target.is_active !== false,
      comments_enabled: target.comments_enabled !== false,
      comments_crawl_mode: target.comments_crawl_mode || "ALL",
      comments_min_count: target.comments_min_count ?? DEFAULT_COMMENTS_MIN_COUNT,
      geo_city: target.geo_context?.city || "",
      geo_province: target.geo_context?.province || "",
      geo_country: target.geo_context?.country || "Indonesia",
    });
  }

  async function handleSaveEdit() {
    if (!editingTarget) {
      return;
    }
    const values = await editForm.validateFields();
    const { geo_city, geo_province, geo_country, ...accountValues } = values;
    const payload = {
      ...accountValues,
      geo_context: buildGeoContext({
        city: geo_city,
        province: geo_province,
        country: geo_country,
      }),
      comments_min_count:
        values.comments_crawl_mode === "MIN_COMMENT_COUNT"
          ? values.comments_min_count ?? DEFAULT_COMMENTS_MIN_COUNT
          : null,
    };
    setBusy(true);
    setStatus(`Memperbarui target account @${editingTarget.username}...`);
    try {
      await updatePlatformTargetAccount(platform, editingTarget.id, payload);
      await onRefreshTargets();
      setEditingTarget(null);
      setStatus(
        `Target account @${values.username} berhasil diperbarui.`,
      );
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  function renderBooleanTag(value: boolean, activeLabel = "Aktif", inactiveLabel = "Nonaktif") {
    return value ? <Tag color="success">{activeLabel}</Tag> : <Tag color="default">{inactiveLabel}</Tag>;
  }

  function formatMetric(value?: number | null) {
    if (typeof value !== "number" || Number.isNaN(value)) {
      return "-";
    }
    return new Intl.NumberFormat("id-ID").format(value);
  }

  const columns: ColumnsType<SocialTargetAccount> = [
    {
      title: "Profile",
      key: "profile",
      width: 290,
      render: (_, target) => (
        <div className="target-profile-cell">
          <TargetProfileAvatar target={target} />
          <div className="target-profile-meta">
            <Text strong className="target-profile-label">
              {target.label || target.username}
            </Text>
            <Text type="secondary">@{target.username}</Text>
            <div className="target-profile-tags">
              <Tag>{target.account_type || "-"}</Tag>
              {renderBooleanTag(target.is_active !== false, "Aktif", "Nonaktif")}
              {renderBooleanTag(target.comments_enabled !== false, "Comments On", "Comments Off")}
            </div>
          </div>
        </div>
      ),
    },
    {
      title: "Stats",
      key: "stats",
      width: 300,
      render: (_, target) => (
        <div className="target-stats-grid">
          <div className="target-stat-card">
            <Text type="secondary">Posts</Text>
            <Text strong>{formatMetric(target.post_count)}</Text>
          </div>
          <div className="target-stat-card">
            <Text type="secondary">Followers</Text>
            <Text strong>{formatMetric(target.follower_count)}</Text>
          </div>
          <div className="target-stat-card">
            <Text type="secondary">Following</Text>
            <Text strong>{formatMetric(target.following_count)}</Text>
          </div>
        </div>
      ),
    },
    {
      title: "Description",
      key: "description",
      render: (_, target) => (
        <div className="target-description-cell">
          <Text className="table-cell-wrap">
            {target.profile_description || "-"}
          </Text>
          <Text type="secondary" className="table-cell-wrap">
            {target.target_url}
          </Text>
          {target.geo_context ? (
            <Text type="secondary" className="table-cell-wrap">
              {formatGeoContext(target.geo_context)}
            </Text>
          ) : null}
        </div>
      ),
    },
    {
      title: "Aksi",
      key: "action",
      width: 92,
      render: (_, target) => (
        <Space>
          <Tooltip title="Edit Target">
            <Button shape="circle" icon={<EditOutlined />} onClick={() => openEditModal(target)} disabled={busy} aria-label="Edit Target" />
          </Tooltip>
          <Tooltip title="Hapus Target">
            <Button danger shape="circle" icon={<DeleteOutlined />} onClick={() => void handleDeleteTarget(target.id)} disabled={busy} aria-label="Hapus Target" />
          </Tooltip>
        </Space>
      ),
    },
  ];

  return (
    <section className="page-section">
      <Row gutter={[18, 18]}>
        <Col xs={24} lg={8}>
          <Space direction="vertical" size={18} style={{ width: "100%" }}>
            <Card
              className="panel-card"
              title={
                <div className="panel-card-title">
                  <Text className="eyebrow-text">Social Targets</Text>
                  <Space size={8} align="center">
                    <Title level={4} className="panel-card-heading" style={{ marginBottom: 0 }}>
                      Tambah target account
                    </Title>
                    <Tooltip title="Status aktif target dikelola lewat menu edit.">
                      <InfoCircleOutlined style={{ color: "rgba(20, 32, 74, 0.45)" }} />
                    </Tooltip>
                  </Space>
                </div>
              }
            >
              <Form layout="vertical" onSubmitCapture={(event) => void handleCreateTarget(event as FormEvent<HTMLFormElement>)}>
                <Form.Item label="Label">
                  <Input value={label} placeholder="Mis. Narasi" onChange={(event) => setLabel(event.target.value)} />
                </Form.Item>
                <Form.Item label="Username">
                  <Input value={username} placeholder="narasinewsroom" onChange={(event) => setUsername(event.target.value)} />
                </Form.Item>
                <Form.Item label="Account Type" required>
                  <Select
                    value={accountType}
                    placeholder="Pilih jenis account"
                    options={ACCOUNT_TYPE_OPTIONS}
                    onChange={(value) => setAccountType(value)}
                  />
                </Form.Item>
                <Row gutter={10}>
                  <Col xs={24} md={12}>
                    <Form.Item label="Geo City">
                      <Input value={geoCity} placeholder="Makassar" onChange={(event) => setGeoCity(event.target.value)} />
                    </Form.Item>
                  </Col>
                  <Col xs={24} md={12}>
                    <Form.Item label="Geo Province">
                      <Input value={geoProvince} placeholder="Sulawesi Selatan" onChange={(event) => setGeoProvince(event.target.value)} />
                    </Form.Item>
                  </Col>
                  <Col xs={24}>
                    <Form.Item label="Geo Country">
                      <Input value={geoCountry} placeholder="Indonesia" onChange={(event) => setGeoCountry(event.target.value)} />
                    </Form.Item>
                  </Col>
                </Row>
                <Form.Item label="Comments Stage">
                  <Switch
                    checked={commentsEnabled}
                    checkedChildren="On"
                    unCheckedChildren="Off"
                    onChange={setCommentsEnabled}
                  />
                </Form.Item>
                {commentsEnabled ? (
                  <Form.Item label="Crawl Comments">
                    <Select
                      value={commentsCrawlMode}
                      options={COMMENT_CRAWL_MODE_OPTIONS}
                      onChange={(value) => setCommentsCrawlMode(value)}
                    />
                  </Form.Item>
                ) : null}
                {commentsEnabled && commentsCrawlMode === "MIN_COMMENT_COUNT" ? (
                  <Form.Item label="Minimum Comments">
                    <InputNumber
                      min={0}
                      precision={0}
                      value={commentsMinCount}
                      style={{ width: "100%" }}
                      onChange={(value) =>
                        setCommentsMinCount(typeof value === "number" ? value : DEFAULT_COMMENTS_MIN_COUNT)
                      }
                    />
                  </Form.Item>
                ) : null}
                <Space wrap>
                  <Button type="primary" htmlType="submit" loading={busy}>
                    Tambah Target
                  </Button>
                  <Tooltip title="Refresh Targets">
                    <Button shape="circle" icon={<ReloadOutlined />} onClick={() => void onRefreshTargets()} aria-label="Refresh Targets" />
                  </Tooltip>
                </Space>
              </Form>
            </Card>

            <Card
              className="panel-card"
              title={
                <div className="panel-card-title">
                  <Text className="eyebrow-text">Profile Sync</Text>
                  <Title level={4} className="panel-card-heading" style={{ marginBottom: 0 }}>
                    Sync target profile
                  </Title>
                </div>
              }
            >
              <Space direction="vertical" size={14} style={{ width: "100%" }}>
                <div className="soft-block">
                  <Text className="eyebrow-text">Target Selection</Text>
                  <Form layout="vertical">
                    <Form.Item label="Social Account" style={{ marginBottom: 12 }}>
                      <Select
                        value={selectedAccountId || undefined}
                        placeholder="Pilih social account"
                        options={accounts.map((account) => ({
                          value: account.id,
                          label: account.label || account.username || account.account_key,
                        }))}
                        onChange={(value) => void onSelectAccount(value)}
                      />
                    </Form.Item>
                    <Form.Item label="Target Accounts" style={{ marginBottom: 0 }}>
                      <Select
                        mode="multiple"
                        value={selectedSyncTargetIds}
                        placeholder="Pilih satu atau lebih target"
                        options={selectableTargets.map((target) => ({
                          value: target.id,
                          label: `@${target.username}`,
                        }))}
                        onChange={(value) => setSelectedSyncTargetIds(value)}
                        optionFilterProp="label"
                      />
                    </Form.Item>
                  </Form>
                </div>

                <div className="soft-block">
                  <Text className="eyebrow-text">Stage Config</Text>
                  <Form layout="vertical">
                    <Form.Item label="Profile Extraction Config" style={{ marginBottom: 0 }}>
                      <Select
                        value={selectedProfileConfigId || undefined}
                        placeholder="Pilih config profile"
                        options={profileConfigs.map((config) => ({
                          value: config.id,
                          label: extractionConfigOptionLabel(config, profileConfigs),
                        }))}
                        onChange={setSelectedProfileConfigId}
                      />
                    </Form.Item>
                  </Form>
                </div>

                <div className="soft-block dashed">
                  <Text className="eyebrow-text">Action</Text>
                  <Button type="primary" loading={busy} onClick={() => void handleSyncProfiles()}>
                    Sync
                  </Button>
                </div>

                {syncSummary ? (
                  <Alert
                    type={syncSummary.failed_count > 0 ? "warning" : "success"}
                    showIcon
                    message={`Berhasil ${syncSummary.synced_count}, gagal ${syncSummary.failed_count}`}
                    description={syncSummary.items.map((item) => `@${item.username}: ${item.message}`).join(" | ")}
                  />
                ) : null}
              </Space>
            </Card>

            <Text type="secondary" style={{ display: "block", fontSize: 12 }}>
              {status}
            </Text>
          </Space>
        </Col>

        <Col xs={24} lg={16}>
          <Card
            className="panel-card"
            title={
              <div className="panel-card-title">
                <Text className="eyebrow-text">Target List</Text>
                <Title level={4} className="panel-card-heading">
                  {platform === "instagram" ? "Daftar target Instagram" : "Daftar target"}
                </Title>
              </div>
            }
          >
            <Table<SocialTargetAccount>
              rowKey="id"
              columns={columns}
              dataSource={targets}
              locale={{ emptyText: "Belum ada target account untuk platform ini." }}
              pagination={{ pageSize: 10, showSizeChanger: false }}
              scroll={{ x: 980 }}
            />
          </Card>
        </Col>
      </Row>

      <Modal
        title={editingTarget ? `Edit @${editingTarget.username}` : "Edit target"}
        open={editingTarget !== null}
        onCancel={() => setEditingTarget(null)}
        onOk={() => void handleSaveEdit()}
        okText="Simpan"
        confirmLoading={busy}
        destroyOnHidden
      >
        <Form form={editForm} layout="vertical">
          <Form.Item label="Label" name="label">
            <Input placeholder="Mis. Narasi" />
          </Form.Item>
          <Form.Item
            label="Username"
            name="username"
            rules={[{ required: true, message: "Username target wajib diisi." }]}
          >
            <Input placeholder="narasinewsroom" />
          </Form.Item>
          <Form.Item
            label="Account Type"
            name="account_type"
            rules={[{ required: true, message: "Pilih account type target." }]}
          >
            <Select options={ACCOUNT_TYPE_OPTIONS} />
          </Form.Item>
          <Row gutter={10}>
            <Col xs={24} md={12}>
              <Form.Item label="Geo City" name="geo_city">
                <Input placeholder="Makassar" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item label="Geo Province" name="geo_province">
                <Input placeholder="Sulawesi Selatan" />
              </Form.Item>
            </Col>
            <Col xs={24}>
              <Form.Item label="Geo Country" name="geo_country">
                <Input placeholder="Indonesia" />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item label="Is Active" name="is_active" valuePropName="checked">
            <Switch checkedChildren="On" unCheckedChildren="Off" />
          </Form.Item>
          <Form.Item label="Comments Stage" name="comments_enabled" valuePropName="checked">
            <Switch checkedChildren="On" unCheckedChildren="Off" />
          </Form.Item>
          {editCommentsEnabled !== false ? (
            <Form.Item label="Crawl Comments" name="comments_crawl_mode">
              <Select options={COMMENT_CRAWL_MODE_OPTIONS} />
            </Form.Item>
          ) : null}
          {editCommentsEnabled !== false && editCommentsCrawlMode === "MIN_COMMENT_COUNT" ? (
            <Form.Item
              label="Minimum Comments"
              name="comments_min_count"
              rules={[{ required: true, message: "Minimum comments wajib diisi." }]}
            >
              <InputNumber min={0} precision={0} style={{ width: "100%" }} />
            </Form.Item>
          ) : null}
        </Form>
      </Modal>
    </section>
  );
}
