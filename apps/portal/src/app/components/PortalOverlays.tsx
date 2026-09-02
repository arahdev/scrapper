import { Drawer as AntDrawer, Modal as AntModal } from "antd";
import type { DrawerProps, ModalProps } from "antd";
import { useCallback } from "react";

import { useCloseOnBack } from "@/app/hooks/useCloseOnBack";

export function PortalDrawer({ open, onClose, ...props }: DrawerProps) {
  const closeFromBack = useCallback(() => {
    onClose?.(undefined as never);
  }, [onClose]);

  useCloseOnBack(Boolean(open), closeFromBack);

  return <AntDrawer {...props} open={open} onClose={onClose} />;
}

export function PortalModal({ open, onCancel, ...props }: ModalProps) {
  const closeFromBack = useCallback(() => {
    onCancel?.(undefined as never);
  }, [onCancel]);

  useCloseOnBack(Boolean(open), closeFromBack);

  return <AntModal {...props} open={open} onCancel={onCancel} />;
}
