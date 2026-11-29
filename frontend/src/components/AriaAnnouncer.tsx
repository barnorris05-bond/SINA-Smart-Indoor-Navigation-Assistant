import React from 'react';
import type { Decision, Provenance } from '../types/notch';
import { DECISION_LABEL } from './StateIndicator';

interface AriaAnnouncerProps {
  decision: Decision | null;
  provenance: Provenance | null;
  alertText?: string | null;
}

/**
 * AriaAnnouncer
 * Accessible ARIA live region announcing decision updates and critical alerts
 * cleanly to screen readers without UI clutter.
 */
export const AriaAnnouncer: React.FC<AriaAnnouncerProps> = ({
  decision,
  provenance,
  alertText,
}) => {
  const statusMessage = decision
    ? `Navigation: ${DECISION_LABEL[decision]}. ${provenance ? `Depth ${provenance}.` : ''}`
    : 'Waiting for navigation frames.';

  return (
    <div
      role="region"
      aria-label="Navigation Status Announcements"
      style={{
        position: 'absolute',
        width: '1px',
        height: '1px',
        padding: 0,
        margin: '-1px',
        overflow: 'hidden',
        clip: 'rect(0, 0, 0, 0)',
        whiteSpace: 'nowrap',
        border: 0,
      }}
    >
      <div aria-live="assertive" aria-atomic="true">
        {decision === 'STOP' ? `EMERGENCY STOP. ${statusMessage}` : statusMessage}
      </div>
      {alertText && (
        <div aria-live="polite" aria-atomic="true">
          {alertText}
        </div>
      )}
    </div>
  );
};
