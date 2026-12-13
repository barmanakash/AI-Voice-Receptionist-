import {
  Activity,
  Bot,
  BookOpen,
  CalendarDays,
  Contact,
  CreditCard,
  History,
  LayoutDashboard,
  Phone,
  PhoneCall,
  Settings,
  Target,
  Users,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  key: string; // URL segment under /dashboard ("" = overview)
  label: string;
  icon: LucideIcon;
  built: boolean; // false = placeholder page until the screen is implemented
};

/** Navigation from the product spec. Flip `built` to true as each screen is implemented. */
export const NAV_ITEMS: NavItem[] = [
  { key: "", label: "Overview", icon: LayoutDashboard, built: true },
  { key: "receptionist", label: "AI Receptionist", icon: Bot, built: true },
  { key: "live-calls", label: "Live Calls", icon: PhoneCall, built: true },
  { key: "call-history", label: "Call History", icon: History, built: true },
  { key: "appointments", label: "Appointments", icon: CalendarDays, built: true },
  { key: "customers", label: "Customers", icon: Contact, built: true },
  { key: "leads", label: "Leads", icon: Target, built: true },
  { key: "knowledge-base", label: "Knowledge Base", icon: BookOpen, built: true },
  { key: "phone-numbers", label: "Phone Numbers", icon: Phone, built: true },
  { key: "analytics", label: "Analytics", icon: Activity, built: true },
  { key: "team", label: "Team", icon: Users, built: true },
  { key: "billing", label: "Billing", icon: CreditCard, built: true },
  { key: "settings", label: "Settings", icon: Settings, built: true },
];

export const hrefFor = (item: NavItem) => (item.key ? `/dashboard/${item.key}` : "/dashboard");
