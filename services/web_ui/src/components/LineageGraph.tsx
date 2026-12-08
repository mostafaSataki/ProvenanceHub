import { useState, useEffect, useRef, Fragment } from 'react';
import {
  Database,
  PlayCircle,
  Cpu,
  CheckCircle,
  FileSignature,
  Rocket,
  Info,
  Copy,
  Check,
  X,
  ShieldCheck,
  GitBranch,
  Grid,
  MoveRight,
} from 'lucide-react';
import type { LineageGraphResponse, LineageNode } from '../types';
import { api } from '../services/api';

interface LineageGraphProps {
  versionId: string;
  modelName: string;
  versionTag: string;
}

const DAG_CARD_WIDTH = 250;
const DAG_CONN_WIDTH = 95;

export function LineageGraph({
  versionId,
  modelName,
  versionTag,
}: LineageGraphProps) {
  const [lineageData, setLineageData] = useState<LineageGraphResponse | null>(null);
  const [selectedNode, setSelectedNode] = useState<LineageNode | null>(null);
  const [loading, setLoading] = useState(true);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [layoutMode, setLayoutMode] = useState<'serpentine' | 'linear'>('serpentine');
  const [containerWidth, setContainerWidth] = useState<number>(1200);

  const viewportRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let isMounted = true;
    const loadLineage = async () => {
      setLoading(true);
      try {
        const data = await api.getModelLineage(versionId);
        if (isMounted) {
          const STAGE_ORDER: Record<string, number> = {
            source_code: 10,
            dataset_version: 20,
            training_run: 30,
            model_version: 40,
            evaluation: 50,
            approval: 60,
            deployment: 70,
          };
          const sortedNodes = [...data.nodes].sort((a, b) => {
            const ordA = STAGE_ORDER[a.category] ?? 99;
            const ordB = STAGE_ORDER[b.category] ?? 99;
            return ordA - ordB;
          });
          const processedData = {
            ...data,
            nodes: sortedNodes,
          };
          setLineageData(processedData);
          const rootNode =
            sortedNodes.find(
              (n) =>
                n.id === versionId ||
                n.id === `model_version:${versionId}` ||
                n.id.endsWith(versionId)
            ) || sortedNodes[0];
          setSelectedNode(rootNode || null);
        }
      } finally {
        if (isMounted) {
          setLoading(false);
        }
      }
    };

    loadLineage();
    return () => {
      isMounted = false;
    };
  }, [versionId]);

  // Responsive column calculation based on available viewport width
  useEffect(() => {
    if (!viewportRef.current) return;
    const updateWidth = () => {
      if (viewportRef.current) {
        const w = viewportRef.current.clientWidth;
        if (w > 0) setContainerWidth(w);
      }
    };

    updateWidth();
    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.width > 0) {
          setContainerWidth(entry.contentRect.width);
        }
      }
    });

    observer.observe(viewportRef.current);
    return () => observer.disconnect();
  }, [loading, selectedNode]);

  // Dynamically calculate the optimal number of columns to fit the available width
  // Card = 220px, Connector = 95px
  const availableWidth = Math.max(0, containerWidth - 24);
  const cols = Math.max(
    1,
    Math.floor((availableWidth + DAG_CONN_WIDTH) / (DAG_CARD_WIDTH + DAG_CONN_WIDTH))
  );

  const handleCopy = (text: string, key: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  const getNodeIcon = (category: LineageNode['category']) => {
    switch (category) {
      case 'source_code':
        return <GitBranch size={18} className="node-icon text-amber" />;
      case 'dataset_version':
        return <Database size={18} className="node-icon text-cyan" />;
      case 'training_run':
        return <PlayCircle size={18} className="node-icon text-blue" />;
      case 'model_version':
        return <Cpu size={18} className="node-icon text-emerald" />;
      case 'evaluation':
        return <CheckCircle size={18} className="node-icon text-purple" />;
      case 'approval':
        return <FileSignature size={18} className="node-icon text-amber" />;
      case 'deployment':
        return <Rocket size={18} className="node-icon text-rose" />;
      default:
        return <Info size={18} className="node-icon" />;
    }
  };

  const getNodeCategoryLabel = (category: LineageNode['category']) => {
    switch (category) {
      case 'source_code':
        return 'Git Source Commit';
      case 'dataset_version':
        return 'lakeFS Dataset Version';
      case 'training_run':
        return 'MLflow Training Run';
      case 'model_version':
        return 'Target Model Version';
      case 'evaluation':
        return 'Quality Gate Evaluation';
      case 'approval':
        return 'Governance Approval';
      case 'deployment':
        return 'Production Deployment';
      default:
        return 'Artifact';
    }
  };

  const getRelationType = (sourceNode: LineageNode, targetNode: LineageNode): string => {
    // 1. Direct edge between source and target
    const directEdge = lineageData?.edges.find(
      (e) =>
        (e.source_id === sourceNode.id && e.target_id === targetNode.id) ||
        (e.source_id === targetNode.id && e.target_id === sourceNode.id)
    );
    if (directEdge?.relation_type) return directEdge.relation_type;

    // 2. If target is approval and has an edge from model_version
    if (targetNode.category === 'approval') {
      const edge = lineageData?.edges.find((e) => e.target_id === targetNode.id || e.source_id === targetNode.id);
      if (edge?.relation_type) return edge.relation_type;
      return 'APPROVED_BY';
    }

    // 3. If target is deployment and has an edge from model_version
    if (targetNode.category === 'deployment') {
      const edge = lineageData?.edges.find((e) => e.target_id === targetNode.id || e.source_id === targetNode.id);
      if (edge?.relation_type) return edge.relation_type;
      return 'PROMOTED_TO';
    }

    // 4. If target is evaluation and has an edge from model_version
    if (targetNode.category === 'evaluation') {
      const edge = lineageData?.edges.find((e) => e.target_id === targetNode.id || e.source_id === targetNode.id);
      if (edge?.relation_type) return edge.relation_type;
      return 'EVALUATED_BY';
    }

    // 5. Source code -> dataset version
    if (sourceNode.category === 'source_code' && targetNode.category === 'dataset_version') {
      return 'DATA_VERSIONED';
    }

    return 'CONNECTED';
  };

  const formatRelationLabel = (relation: string): string => {
    switch (relation) {
      case 'CODE_COMMITTED':
        return 'Code Commit';
      case 'CONSUMED_DATASET':
        return 'Consumed Data';
      case 'DATA_VERSIONED':
        return 'Data Version';
      case 'BASE_MODEL_USED':
        return 'Base Model';
      case 'PRODUCED_MODEL':
        return 'Produced Model';
      case 'EVALUATED_BY':
        return 'Evaluated By';
      case 'EVALUATED_WITH':
        return 'Evaluated With';
      case 'APPROVED_BY':
        return 'Approved By';
      case 'DERIVED_FROM':
        return 'Derived From';
      case 'PROMOTED_TO':
        return 'Promoted To';
      case 'PRODUCES_DATASET':
        return 'Produces Data';
      case 'GENERATED_BY_MODEL':
        return 'Generated By';
      case 'CONNECTED':
        return 'Connected';
      default:
        return relation
          .replace(/_/g, ' ')
          .toLowerCase()
          .replace(/\b\w/g, (c) => c.toUpperCase());
    }
  };

  const renderNodeCard = (node: LineageNode) => {
    const isSelected = selectedNode?.id === node.id;
    const isTargetVersion =
      node.id === versionId ||
      node.id === `model_version:${versionId}` ||
      node.id.endsWith(versionId);

    return (
      <div
        key={node.id}
        className={`dag-node-card ${node.category} ${isSelected ? 'selected' : ''} ${isTargetVersion ? 'target-root' : ''}`}
        onClick={() => setSelectedNode(node)}
        id={`lineage-node-${node.id}`}
      >
        <div className="dag-node-category">
          {getNodeIcon(node.category)}
          <span>{getNodeCategoryLabel(node.category)}</span>
        </div>

        <div className="dag-node-label">{node.label}</div>

        <div className="dag-node-meta-snippet">
          {node.category === 'source_code' && (
            <span>
              Commit:{' '}
              <code>
                {String(node.metadata.git_commit_hash || '').slice(0, 8)}
              </code>
            </span>
          )}
          {node.category === 'dataset_version' && (
            <span>
              lakeFS Commit:{' '}
              <code>
                {String(node.metadata.lakefs_commit_id || '').slice(0, 8)}
              </code>
            </span>
          )}
          {node.category === 'training_run' && (
            <span>
              Run ID:{' '}
              <code>
                {String(node.metadata.mlflow_run_id || node.metadata.training_run_id || '').slice(0, 10)}
              </code>
            </span>
          )}
          {node.category === 'model_version' && (
            <span className="badge badge-deployed">TARGET ARTIFACT</span>
          )}
          {node.category === 'evaluation' && (
            <span className="badge badge-approved">
              STATUS: {String(node.metadata.status || 'PASSED')}
            </span>
          )}
          {node.category === 'approval' && (
            <span className="badge badge-approved">
              {String(node.metadata.decision || 'APPROVED')}
            </span>
          )}
          {node.category === 'deployment' && (
            <span className="badge badge-completed">
              {String(node.metadata.stage || 'DEPLOYED')}
            </span>
          )}
        </div>

        <div className="dag-click-hint">Click to inspect →</div>
      </div>
    );
  };

  const renderHorizontalConnector = (
    sourceNode: LineageNode,
    targetNode: LineageNode,
    direction: 'right' | 'left'
  ) => {
    const relation = getRelationType(sourceNode, targetNode);

    return (
      <div
        className={`dag-edge-connector horizontal dir-${direction}`}
        key={`edge-${sourceNode.id}-${targetNode.id}`}
      >
        <div className="edge-track">
          <div className={`edge-pulse-dot dir-${direction}`} />
        </div>
        <svg
          className={`edge-arrow-head horizontal dir-${direction}`}
          width="11"
          height="14"
          viewBox="0 0 11 14"
          aria-hidden="true"
        >
          {direction === 'right' ? (
            <polygon points="1,2 10,7 1,12" fill="currentColor" />
          ) : (
            <polygon points="10,2 1,7 10,12" fill="currentColor" />
          )}
        </svg>
        <div className={`edge-badge-pill horizontal dir-${direction}`} title={relation}>
          {formatRelationLabel(relation)}
        </div>
      </div>
    );
  };

  const renderVerticalTransition = (
    sourceNode: LineageNode,
    targetNode: LineageNode,
    alignRight: boolean
  ) => {
    const relation = getRelationType(sourceNode, targetNode);

    return (
      <div
        className="dag-vertical-transition"
        key={`trans-${sourceNode.id}-${targetNode.id}`}
        style={{ justifyContent: alignRight ? 'flex-end' : 'flex-start' }}
      >
        <div className="dag-vertical-slot">
          <div className="dag-edge-connector vertical">
            <div className="edge-track vertical">
              <div className="edge-pulse-dot vertical" />
            </div>
            <svg
              className="edge-arrow-head vertical"
              width="14"
              height="11"
              viewBox="0 0 14 11"
              aria-hidden="true"
            >
              <polygon points="2,1 7,10 12,1" fill="currentColor" />
            </svg>
            <div className="edge-badge-pill vertical" title={relation}>
              {formatRelationLabel(relation)}
            </div>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="lineage-container glass-panel">
      {/* Lineage Header */}
      <div className="lineage-header">
        <div className="lineage-title-block">
          <div className="lineage-badge">
            <ShieldCheck size={14} />
            <span>AIR-GAPPED AUDIT REPRODUCIBILITY (NFR-002)</span>
          </div>
          <h3>End-to-End Lineage &amp; Provenance: {modelName} ({versionTag})</h3>
          <p>
            Complete immutable dependency trace from upstream dataset versions and Git commit code to quality evaluations, approval sign-off, and cluster deployment.
          </p>
        </div>

        <div className="lineage-header-controls">
          <div className="lineage-legend">
            <div className="legend-item">
              <span className="legend-dot amber" />
              <span>Git</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot cyan" />
              <span>Dataset</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot blue" />
              <span>Training</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot emerald" />
              <span>Artifact</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot purple" />
              <span>Quality Gate</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot rose" />
              <span>Deployment</span>
            </div>
          </div>

          <div className="layout-mode-selector">
            <button
              className={`mode-btn ${layoutMode === 'serpentine' ? 'active' : ''}`}
              onClick={() => setLayoutMode('serpentine')}
              title="Adaptive Serpentine Flow: Automatically adjusts column count based on available space"
            >
              <Grid size={13} />
              <span>Adaptive Flow ({cols} Cols)</span>
            </button>
            <button
              className={`mode-btn ${layoutMode === 'linear' ? 'active' : ''}`}
              onClick={() => setLayoutMode('linear')}
              title="Linear Flow: Continuous single row with horizontal scrolling"
            >
              <MoveRight size={13} />
              <span>Linear Scroll</span>
            </button>
          </div>
        </div>
      </div>

      {loading ? (
        <div className="lineage-loading">
          <div className="loading-spinner" />
          <span>Tracing dependency DAG...</span>
        </div>
      ) : !lineageData ? (
        <div className="lineage-empty">No lineage data available for this version.</div>
      ) : (
        <div className="lineage-body-layout">
          {/* Visual DAG Stage Pipeline */}
          <div className="dag-pipeline-viewport" ref={viewportRef}>
            {layoutMode === 'serpentine' && cols > 1 ? (
              <div
                className="dag-serpentine-canvas"
                style={
                  {
                    '--serpentine-width': `${cols * DAG_CARD_WIDTH + (cols - 1) * DAG_CONN_WIDTH}px`,
                    width: `${cols * DAG_CARD_WIDTH + (cols - 1) * DAG_CONN_WIDTH}px`,
                  } as React.CSSProperties
                }
              >
                {(() => {
                  const rows: {
                    rowNumber: number;
                    isReverse: boolean;
                    nodes: LineageNode[];
                    startIndex: number;
                  }[] = [];

                  for (let i = 0; i < lineageData.nodes.length; i += cols) {
                    const rowNumber = Math.floor(i / cols);
                    const isReverse = rowNumber % 2 === 1;
                    rows.push({
                      rowNumber,
                      isReverse,
                      nodes: lineageData.nodes.slice(i, i + cols),
                      startIndex: i,
                    });
                  }

                  return rows.map((row, rIdx) => {
                    const isLastRow = rIdx === rows.length - 1;
                    const nextRow = !isLastRow ? rows[rIdx + 1] : null;

                    return (
                      <Fragment key={`row-group-${row.rowNumber}`}>
                        <div className={`dag-stages-row ${row.isReverse ? 'reversed' : 'normal'}`}>
                          {row.nodes.map((node, nodeIdxInRow) => {
                            const isLastInRow = nodeIdxInRow === row.nodes.length - 1;
                            const nextNodeInRow = !isLastInRow ? row.nodes[nodeIdxInRow + 1] : null;

                            return (
                              <Fragment key={node.id}>
                                {renderNodeCard(node)}
                                {nextNodeInRow &&
                                  renderHorizontalConnector(
                                    node,
                                    nextNodeInRow,
                                    row.isReverse ? 'left' : 'right'
                                  )}
                              </Fragment>
                            );
                          })}
                        </div>

                        {/* Turn connector to next row */}
                        {nextRow && (() => {
                          const lastNodeOfThisRow = row.nodes[row.nodes.length - 1];
                          const firstNodeOfNextRow = nextRow.nodes[0];
                          const alignRight = !row.isReverse;

                          return renderVerticalTransition(
                            lastNodeOfThisRow,
                            firstNodeOfNextRow,
                            alignRight
                          );
                        })()}
                      </Fragment>
                    );
                  });
                })()}
              </div>
            ) : layoutMode === 'serpentine' && cols === 1 ? (
              <div className="dag-vertical-timeline">
                {lineageData.nodes.map((node, index) => {
                  const nextNode = lineageData.nodes[index + 1];
                  return (
                    <Fragment key={node.id}>
                      {renderNodeCard(node)}
                      {nextNode && renderVerticalTransition(node, nextNode, false)}
                    </Fragment>
                  );
                })}
              </div>
            ) : (
              /* Linear Continuous Flow */
              <div className="dag-stages-flow">
                {lineageData.nodes.map((node, index) => {
                  const nextNode = lineageData.nodes[index + 1];
                  return (
                    <Fragment key={node.id}>
                      {renderNodeCard(node)}
                      {nextNode && renderHorizontalConnector(node, nextNode, 'right')}
                    </Fragment>
                  );
                })}
              </div>
            )}
          </div>

          {/* Node Metadata Inspector Drawer */}
          {selectedNode && (
            <div className="node-inspector-drawer glass-panel">
              <div className="drawer-header">
                <div className="drawer-title-group">
                  {getNodeIcon(selectedNode.category)}
                  <div>
                    <span className="drawer-category-pill">
                      {getNodeCategoryLabel(selectedNode.category)}
                    </span>
                    <h4 className="drawer-node-title">{selectedNode.label}</h4>
                  </div>
                </div>
                <button
                  className="btn-icon"
                  onClick={() => setSelectedNode(null)}
                  aria-label="Close Inspector"
                >
                  <X size={16} />
                </button>
              </div>

              <div className="drawer-body">
                <div className="inspector-field-group">
                  <span className="field-key">NODE ID</span>
                  <div className="code-copy-row">
                    <code>{selectedNode.id}</code>
                    <button
                      className="btn-icon-tiny"
                      onClick={() => handleCopy(selectedNode.id, 'id')}
                      title="Copy ID"
                    >
                      {copiedKey === 'id' ? (
                        <Check size={12} className="text-emerald" />
                      ) : (
                        <Copy size={12} />
                      )}
                    </button>
                  </div>
                </div>

                {/* Dynamic Properties */}
                {Object.entries(selectedNode.metadata).map(([key, value]) => {
                  const displayValue =
                    typeof value === 'object' ? JSON.stringify(value, null, 2) : String(value);

                  const isHashOrUri =
                    key.includes('sha256') ||
                    key.includes('uri') ||
                    key.includes('commit') ||
                    key.includes('url');

                  return (
                    <div key={key} className="inspector-field-group">
                      <span className="field-key">
                        {key.replace(/_/g, ' ').toUpperCase()}
                      </span>
                      {typeof value === 'object' ? (
                        <pre className="inspector-json-block">{displayValue}</pre>
                      ) : isHashOrUri ? (
                        <div className="code-copy-row">
                          <code className="mono-break">{displayValue}</code>
                          <button
                            className="btn-icon-tiny"
                            onClick={() => handleCopy(displayValue, key)}
                            title="Copy Value"
                          >
                            {copiedKey === key ? (
                              <Check size={12} className="text-emerald" />
                            ) : (
                              <Copy size={12} />
                            )}
                          </button>
                        </div>
                      ) : (
                        <span className="field-plain-value">{displayValue}</span>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

      <style>{`
        :root {
          --dag-card-width: 250px;
          --dag-conn-width: 95px;
        }

        .lineage-container {
          padding: 1.75rem;
          display: flex;
          flex-direction: column;
          gap: 1.5rem;
          border-color: rgba(6, 182, 212, 0.2);
          box-shadow: 0 4px 30px rgba(0, 0, 0, 0.5);
        }

        .lineage-header {
          display: flex;
          justify-content: space-between;
          align-items: flex-start;
          gap: 2rem;
          padding-bottom: 1.25rem;
          border-bottom: 1px solid var(--border-subtle);
          flex-wrap: wrap;
        }

        .lineage-title-block {
          max-width: 650px;
        }

        .lineage-badge {
          display: inline-flex;
          align-items: center;
          gap: 0.35rem;
          font-size: 0.68rem;
          font-weight: 700;
          letter-spacing: 0.08em;
          color: var(--accent-cyan);
          background: rgba(6, 182, 212, 0.1);
          padding: 0.15rem 0.55rem;
          border-radius: 9999px;
          margin-bottom: 0.5rem;
        }

        .lineage-title-block h3 {
          font-size: 1.35rem;
          margin-bottom: 0.35rem;
        }

        .lineage-title-block p {
          font-size: 0.825rem;
          color: var(--text-secondary);
          line-height: 1.5;
        }

        .lineage-header-controls {
          display: flex;
          flex-direction: column;
          align-items: flex-end;
          gap: 0.75rem;
        }

        .lineage-legend {
          display: flex;
          align-items: center;
          gap: 0.85rem;
          background: rgba(10, 15, 28, 0.6);
          padding: 0.5rem 0.85rem;
          border-radius: 8px;
          border: 1px solid var(--border-subtle);
          font-size: 0.72rem;
          flex-wrap: wrap;
        }

        .legend-item {
          display: flex;
          align-items: center;
          gap: 0.35rem;
          color: var(--text-secondary);
        }

        .legend-dot {
          width: 8px;
          height: 8px;
          border-radius: 50%;
        }

        .legend-dot.cyan { background: var(--accent-cyan); }
        .legend-dot.blue { background: var(--accent-blue); }
        .legend-dot.emerald { background: var(--accent-emerald); }
        .legend-dot.purple { background: var(--accent-purple); }
        .legend-dot.amber { background: var(--accent-amber); }
        .legend-dot.rose { background: var(--accent-rose, #f43f5e); }

        .layout-mode-selector {
          display: flex;
          align-items: center;
          gap: 0.35rem;
          background: rgba(15, 23, 42, 0.7);
          padding: 0.25rem;
          border-radius: 8px;
          border: 1px solid var(--border-subtle);
          flex-wrap: wrap;
        }

        .mode-btn {
          display: inline-flex;
          align-items: center;
          gap: 0.35rem;
          padding: 0.3rem 0.65rem;
          border-radius: 6px;
          border: 1px solid transparent;
          background: transparent;
          color: var(--text-secondary);
          font-size: 0.72rem;
          font-weight: 500;
          cursor: pointer;
          transition: all var(--transition-fast);
        }

        .mode-btn:hover {
          color: #ffffff;
          background: rgba(255, 255, 255, 0.05);
        }

        .mode-btn.active {
          background: rgba(6, 182, 212, 0.15);
          border-color: rgba(6, 182, 212, 0.4);
          color: var(--accent-cyan);
          font-weight: 600;
        }

        .lineage-body-layout {
          display: flex;
          gap: 1.5rem;
          align-items: flex-start;
          min-height: 480px;
        }

        .dag-pipeline-viewport {
          flex: 1;
          overflow-x: auto;
          overflow-y: visible;
          padding: 0.5rem 0.25rem;
          min-width: 0;
        }

        /* Serpentine Layout Containers */
        .dag-serpentine-canvas {
          display: flex;
          flex-direction: column;
          width: var(--serpentine-width, fit-content);
          box-sizing: border-box;
        }

        .dag-stages-row {
          display: flex;
          align-items: center;
          width: 100%;
          box-sizing: border-box;
        }

        .dag-stages-row.normal {
          flex-direction: row;
          justify-content: flex-start;
        }

        .dag-stages-row.reversed {
          flex-direction: row-reverse;
          justify-content: flex-start; /* In row-reverse, flex-start pins to right edge! */
        }

        .dag-vertical-transition {
          display: flex;
          width: 100%;
          padding: 0.45rem 0;
          box-sizing: border-box;
        }

        .dag-vertical-slot {
          width: var(--dag-card-width, 250px);
          display: flex;
          justify-content: center;
          align-items: center;
          box-sizing: border-box;
        }

        .dag-vertical-timeline {
          display: flex;
          flex-direction: column;
          align-items: center;
          gap: 0;
          width: 100%;
        }

        .dag-stages-flow {
          display: flex;
          align-items: center;
          gap: 0;
          min-width: max-content;
        }

        /* DAG Node Card */
        .dag-node-card {
          width: var(--dag-card-width, 250px);
          min-height: 145px;
          padding: 1.15rem;
          background: rgba(15, 23, 42, 0.7);
          backdrop-filter: blur(12px);
          border: 1px solid var(--border-medium);
          border-radius: 12px;
          cursor: pointer;
          transition: all var(--transition-normal);
          display: flex;
          flex-direction: column;
          gap: 0.65rem;
          position: relative;
          box-sizing: border-box;
          flex-shrink: 0;
        }

        .dag-node-card:hover {
          transform: translateY(-4px);
          background: rgba(22, 33, 58, 0.9);
          border-color: var(--border-cyan);
          box-shadow: 0 8px 24px rgba(6, 182, 212, 0.25);
        }

        .dag-node-card.selected {
          border-color: var(--accent-cyan);
          background: rgba(18, 28, 50, 0.95);
          box-shadow: 0 0 20px rgba(6, 182, 212, 0.35);
        }

        .dag-node-card.target-root {
          border-color: var(--accent-emerald);
          background: rgba(16, 185, 129, 0.08);
          box-shadow: 0 0 20px rgba(16, 185, 129, 0.25);
        }

        .dag-node-category {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          font-size: 0.7rem;
          font-weight: 600;
          text-transform: uppercase;
          letter-spacing: 0.05em;
          color: var(--text-muted);
        }

        .dag-node-label {
          font-weight: 600;
          font-size: 0.925rem;
          color: #ffffff;
          line-height: 1.35;
          word-break: normal;
          overflow-wrap: break-word;
        }

        .dag-node-meta-snippet {
          font-size: 0.72rem;
          color: var(--text-secondary);
        }

        .dag-click-hint {
          font-size: 0.7rem;
          color: var(--accent-cyan);
          font-weight: 500;
          opacity: 0.8;
          margin-top: auto;
          padding-top: 0.25rem;
        }

        /* Connecting Edges */
        .dag-edge-connector.horizontal {
          width: var(--dag-conn-width, 95px);
          height: 50px;
          position: relative;
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
          z-index: 5;
        }

        .dag-edge-connector.vertical {
          width: 120px;
          height: 54px;
          position: relative;
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
          z-index: 5;
        }

        .edge-track {
          position: absolute;
          top: 50%;
          left: 0;
          right: 0;
          height: 2px;
          transform: translateY(-50%);
          background: linear-gradient(90deg, var(--accent-cyan), var(--accent-blue));
          border-radius: 2px;
        }

        .dag-edge-connector.horizontal.dir-left .edge-track {
          background: linear-gradient(270deg, var(--accent-blue), var(--accent-cyan));
        }

        .edge-track.vertical {
          top: 0;
          bottom: 0;
          left: 50%;
          right: auto;
          width: 2px;
          height: 100%;
          transform: translateX(-50%);
          background: linear-gradient(180deg, var(--accent-cyan), var(--accent-blue));
        }

        .edge-arrow-head {
          position: absolute;
          z-index: 6;
          pointer-events: none;
          color: var(--accent-blue);
          filter: drop-shadow(0 0 4px rgba(59, 130, 246, 0.7));
          transition: all var(--transition-fast);
        }

        .edge-arrow-head.horizontal {
          top: 50%;
          transform: translateY(-50%);
        }

        .dag-edge-connector.horizontal.dir-right .edge-arrow-head {
          right: 2px;
          color: var(--accent-blue);
        }

        .dag-edge-connector.horizontal.dir-left .edge-arrow-head {
          left: 2px;
          color: var(--accent-cyan);
          filter: drop-shadow(0 0 4px rgba(6, 182, 212, 0.7));
        }

        .edge-arrow-head.vertical {
          top: auto;
          bottom: 2px;
          left: 50%;
          transform: translateX(-50%);
          color: var(--accent-blue);
        }

        .edge-pulse-dot {
          position: absolute;
          width: 8px;
          height: 8px;
          border-radius: 50%;
          background: #38bdf8;
          box-shadow: 0 0 8px #38bdf8;
          pointer-events: none;
        }

        .edge-pulse-dot.dir-right {
          top: -3px;
          animation: pulse-travel-right 2.2s infinite ease-in-out;
        }

        .edge-pulse-dot.dir-left {
          top: -3px;
          animation: pulse-travel-left 2.2s infinite ease-in-out;
        }

        .edge-pulse-dot.vertical {
          left: -3px;
          top: 0;
          animation: pulse-travel-down 2.2s infinite ease-in-out;
        }

        @keyframes pulse-travel-right {
          0% { left: 0%; opacity: 0; }
          20% { opacity: 1; }
          80% { opacity: 1; }
          100% { left: 100%; opacity: 0; }
        }

        @keyframes pulse-travel-left {
          0% { left: 100%; opacity: 0; }
          20% { opacity: 1; }
          80% { opacity: 1; }
          100% { left: 0%; opacity: 0; }
        }

        @keyframes pulse-travel-down {
          0% { top: 0%; opacity: 0; }
          20% { opacity: 1; }
          80% { opacity: 1; }
          100% { top: 100%; opacity: 0; }
        }

        .edge-badge-pill {
          position: absolute;
          top: 50%;
          transform: translate(-50%, -50%);
          background: rgba(10, 16, 30, 0.95);
          border: 1px solid rgba(6, 182, 212, 0.35);
          border-radius: 9999px;
          padding: 2px 7px;
          font-size: 0.58rem;
          font-weight: 600;
          color: #cbd5e1;
          font-family: var(--font-mono);
          white-space: nowrap;
          z-index: 4;
          box-shadow: 0 2px 8px rgba(0, 0, 0, 0.5);
          letter-spacing: 0.02em;
          backdrop-filter: blur(8px);
          transition: all var(--transition-fast);
        }

        .edge-badge-pill.horizontal.dir-right {
          left: calc(50% - 7px);
        }

        .edge-badge-pill.horizontal.dir-left {
          left: calc(50% + 7px);
        }

        .edge-badge-pill.vertical {
          left: 50%;
          top: calc(50% - 4px);
        }

        .edge-badge-pill:hover {
          border-color: var(--accent-cyan);
          color: #ffffff;
          box-shadow: 0 0 10px rgba(6, 182, 212, 0.4);
        }

        /* Inspector Drawer */
        .node-inspector-drawer {
          width: 380px;
          background: rgba(14, 20, 35, 0.95);
          backdrop-filter: blur(20px);
          border: 1px solid var(--border-medium);
          border-radius: 12px;
          padding: 1.25rem;
          display: flex;
          flex-direction: column;
          gap: 1.15rem;
          max-height: 600px;
          overflow-y: auto;
          flex-shrink: 0;
        }

        .drawer-header {
          display: flex;
          justify-content: space-between;
          align-items: flex-start;
          padding-bottom: 0.85rem;
          border-bottom: 1px solid var(--border-subtle);
        }

        .drawer-title-group {
          display: flex;
          align-items: center;
          gap: 0.75rem;
        }

        .drawer-category-pill {
          font-size: 0.65rem;
          font-weight: 700;
          text-transform: uppercase;
          color: var(--accent-cyan);
          letter-spacing: 0.06em;
        }

        .drawer-node-title {
          font-size: 1rem;
          font-weight: 600;
          color: #ffffff;
          line-height: 1.25;
        }

        .drawer-body {
          display: flex;
          flex-direction: column;
          gap: 1rem;
        }

        .inspector-field-group {
          display: flex;
          flex-direction: column;
          gap: 0.25rem;
        }

        .field-key {
          font-size: 0.68rem;
          font-weight: 700;
          color: var(--text-muted);
          letter-spacing: 0.06em;
        }

        .code-copy-row {
          display: flex;
          align-items: center;
          justify-content: space-between;
          background: rgba(8, 12, 22, 0.8);
          border: 1px solid var(--border-subtle);
          padding: 0.45rem 0.65rem;
          border-radius: 6px;
        }

        .code-copy-row code {
          font-size: 0.75rem;
          color: #cbd5e1;
        }

        .mono-break {
          word-break: break-all;
        }

        .field-plain-value {
          font-size: 0.825rem;
          color: var(--text-primary);
        }

        .inspector-json-block {
          background: rgba(8, 12, 22, 0.8);
          border: 1px solid var(--border-subtle);
          padding: 0.65rem;
          border-radius: 6px;
          font-size: 0.72rem;
          color: #93c5fd;
          max-height: 180px;
          overflow: auto;
        }

        .lineage-loading, .lineage-empty {
          padding: 3rem;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          gap: 0.75rem;
          color: var(--text-muted);
        }

        /* Light Theme Adaptation for Lineage Graph */
        [data-theme="light"] .lineage-title-block h3 {
          color: #0f172a;
        }

        [data-theme="light"] .lineage-title-block p {
          color: #475569;
        }

        [data-theme="light"] .lineage-badge {
          background: rgba(2, 132, 199, 0.1);
          color: #0284c7;
        }

        [data-theme="light"] .lineage-legend {
          background: #f8fafc;
          border: 1px solid rgba(0, 0, 0, 0.08);
        }

        [data-theme="light"] .legend-item {
          color: #475569;
        }

        [data-theme="light"] .layout-mode-selector {
          background: #f1f5f9;
          border-color: rgba(0, 0, 0, 0.08);
        }

        [data-theme="light"] .mode-btn {
          color: #475569;
        }

        [data-theme="light"] .mode-btn:hover {
          color: #0f172a;
          background: rgba(0, 0, 0, 0.04);
        }

        [data-theme="light"] .mode-btn.active {
          background: #e0f2fe;
          border-color: #38bdf8;
          color: #0284c7;
        }

        [data-theme="light"] .dag-node-card {
          background: #ffffff;
          border: 1px solid rgba(0, 0, 0, 0.12);
          box-shadow: 0 4px 14px rgba(0, 0, 0, 0.04);
        }

        [data-theme="light"] .dag-node-card:hover {
          background: #f8fafc;
          border-color: #0284c7;
          box-shadow: 0 8px 24px rgba(2, 132, 199, 0.12);
        }

        [data-theme="light"] .dag-node-card.selected {
          background: #f0f9ff;
          border-color: #0284c7;
          box-shadow: 0 0 0 2px rgba(2, 132, 199, 0.2), 0 8px 20px rgba(2, 132, 199, 0.08);
        }

        [data-theme="light"] .dag-node-card.target-root {
          background: #ecfdf5;
          border-color: #10b981;
          box-shadow: 0 0 0 2px rgba(16, 185, 129, 0.2), 0 8px 20px rgba(16, 185, 129, 0.08);
        }

        [data-theme="light"] .dag-node-category {
          color: #64748b;
        }

        [data-theme="light"] .dag-node-label {
          color: #0f172a;
        }

        [data-theme="light"] .dag-node-meta-snippet {
          color: #475569;
        }

        [data-theme="light"] .dag-node-meta-snippet code {
          background: #f1f5f9;
          color: #0f172a;
        }

        [data-theme="light"] .dag-click-hint {
          color: #0284c7;
        }

        [data-theme="light"] .edge-track {
          background: linear-gradient(90deg, #0284c7, #2563eb);
        }

        [data-theme="light"] .dag-edge-connector.horizontal.dir-left .edge-track {
          background: linear-gradient(270deg, #2563eb, #0284c7);
        }

        [data-theme="light"] .edge-track.vertical {
          background: linear-gradient(180deg, #0284c7, #2563eb);
        }

        [data-theme="light"] .edge-arrow-head {
          color: #2563eb;
          filter: drop-shadow(0 1px 2px rgba(37, 99, 235, 0.4));
        }

        [data-theme="light"] .dag-edge-connector.horizontal.dir-left .edge-arrow-head {
          color: #0284c7;
          filter: drop-shadow(0 1px 2px rgba(2, 132, 199, 0.4));
        }

        [data-theme="light"] .edge-pulse-dot {
          background: #0284c7;
          box-shadow: 0 0 8px #0284c7;
        }

        [data-theme="light"] .edge-badge-pill {
          background: #ffffff;
          border-color: rgba(2, 132, 199, 0.35);
          color: #334155;
          box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08);
        }

        [data-theme="light"] .edge-badge-pill:hover {
          border-color: #0284c7;
          color: #0284c7;
        }

        [data-theme="light"] .node-inspector-drawer {
          background: #ffffff;
          border: 1px solid rgba(0, 0, 0, 0.1);
          box-shadow: 0 8px 30px rgba(0, 0, 0, 0.08);
        }

        [data-theme="light"] .drawer-header {
          border-bottom-color: rgba(0, 0, 0, 0.08);
        }

        [data-theme="light"] .drawer-node-title {
          color: #0f172a;
        }

        [data-theme="light"] .drawer-category-pill {
          color: #0284c7;
        }

        [data-theme="light"] .field-key {
          color: #64748b;
        }

        [data-theme="light"] .field-plain-value {
          color: #0f172a;
        }

        [data-theme="light"] .code-copy-row {
          background: #f8fafc;
          border: 1px solid rgba(0, 0, 0, 0.08);
        }

        [data-theme="light"] .code-copy-row code {
          color: #0f172a;
        }

        [data-theme="light"] .inspector-json-block {
          background: #f8fafc;
          border: 1px solid rgba(0, 0, 0, 0.08);
          color: #0284c7;
        }
      `}</style>
    </div>
  );
}
