import type { LucideIcon } from 'lucide-react';
import {
  Box,
  Globe,
  HardDrive,
  Monitor,
  Network,
  Router,
  Scale,
  Server,
  Shield,
  Wifi,
} from 'lucide-react';

export interface DeviceIconDescriptor {
  icon: LucideIcon;
  roleLabel: string;
  isUnknownType: boolean;
  isLogicalForwarder: boolean;
  capabilityDisclosure: string | null;
}

const LOGICAL_FORWARDING_DISCLOSURE =
  'OpenFlow Forwarding Switch — operates as a pure OpenFlow forwarding switch unless stateful rules are explicitly implemented in the controller.';

const ICON_BY_TYPE: Record<string, Omit<DeviceIconDescriptor, 'isUnknownType'>> = {
  switch: {
    icon: Network,
    roleLabel: 'OpenFlow Switch',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  leaf: {
    icon: Network,
    roleLabel: 'Leaf Switch',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  spine: {
    icon: Router,
    roleLabel: 'Spine Switch',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  aggregation: {
    icon: Network,
    roleLabel: 'Aggregation Switch',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  access: {
    icon: Wifi,
    roleLabel: 'Access Switch',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  core: {
    icon: Router,
    roleLabel: 'Transit Switch',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  router: {
    icon: Router,
    roleLabel: 'Router / Switch',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  gateway: {
    icon: Router,
    roleLabel: 'Gateway Switch',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  wan: {
    icon: Globe,
    roleLabel: 'Edge / External Switch',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  edge: {
    icon: Router,
    roleLabel: 'Edge Switch',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  firewall: {
    icon: Shield,
    roleLabel: 'Firewall (Logical)',
    isLogicalForwarder: true,
    capabilityDisclosure: LOGICAL_FORWARDING_DISCLOSURE,
  },
  lb: {
    icon: Scale,
    roleLabel: 'Load Balancer (Logical)',
    isLogicalForwarder: true,
    capabilityDisclosure: LOGICAL_FORWARDING_DISCLOSURE,
  },
  server: {
    icon: Server,
    roleLabel: 'Server Endpoint',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  host: {
    icon: Monitor,
    roleLabel: 'Host Endpoint',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  client: {
    icon: Monitor,
    roleLabel: 'Client Endpoint',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  workstation: {
    icon: Monitor,
    roleLabel: 'Workstation',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  endpoint: {
    icon: HardDrive,
    roleLabel: 'Network Endpoint',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
  cloud: {
    icon: Globe,
    roleLabel: 'External Network',
    isLogicalForwarder: false,
    capabilityDisclosure: null,
  },
};

/**
 * Resolves a device icon and Principle II disclosure strictly from configured `node.type`.
 * Never inspects `node.id` or `node.label` (Principle XI.6).
 */
export function resolveDeviceIcon(deviceType: string | null | undefined): DeviceIconDescriptor {
  const key = (deviceType || '').trim().toLowerCase();
  const matched = ICON_BY_TYPE[key];
  if (matched) {
    return { ...matched, isUnknownType: false };
  }

  return {
    icon: Box,
    roleLabel: key ? `Unknown (${key})` : 'Unconfigured Type',
    isUnknownType: true,
    isLogicalForwarder: false,
    capabilityDisclosure: 'Unrecognized device type reported by topology metadata.',
  };
}
