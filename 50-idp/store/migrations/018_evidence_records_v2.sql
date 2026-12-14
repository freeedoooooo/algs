-- 018_evidence_records_v2.sql — 最新抽取链路：计划快照、统一证据和字段派生链。
-- 仅用于已确认放弃历史数据的环境；执行前备份，旧血缘不会迁移。

ALTER TABLE `c1_extract_result`
  ADD COLUMN `route_snapshot_json` json DEFAULT NULL COMMENT '本次路由决策快照',
  ADD COLUMN `plan_snapshot_json` json DEFAULT NULL COMMENT '本次单文档执行计划快照',
  ADD COLUMN `parse_fingerprint` varchar(80) DEFAULT NULL COMMENT '计划绑定的解析指纹',
  ADD COLUMN `gate_result_json` json DEFAULT NULL COMMENT '本次结构门禁结果';

ALTER TABLE `c1_extract_record`
  ADD COLUMN `derivation_json` json DEFAULT NULL COMMENT '字段级输入证据与转换链';

ALTER TABLE `c1_extract_record_lineage`
  ADD COLUMN `source_kind` varchar(16) NOT NULL DEFAULT 'cell' COMMENT 'cell/row/block/text_line/region/page/derived',
  ADD COLUMN `source_id` varchar(160) NOT NULL DEFAULT '' COMMENT 'DocumentMap 资源 ID',
  ADD COLUMN `anchor_role` varchar(16) NOT NULL DEFAULT 'value' COMMENT 'value/label/input',
  ADD COLUMN `parse_fingerprint` varchar(80) DEFAULT NULL COMMENT '证据对应的解析指纹',
  ADD COLUMN `bbox` varchar(128) DEFAULT NULL COMMENT '[x0,y0,x1,y1] JSON 字符串',
  ADD COLUMN `input_refs_json` json DEFAULT NULL COMMENT '派生值输入证据 ID',
  ADD COLUMN `transforms_json` json DEFAULT NULL COMMENT '按执行顺序记录的转换链',
  DROP COLUMN `table_index`,
  DROP COLUMN `table_scope`,
  DROP COLUMN `cell_bbox`;
