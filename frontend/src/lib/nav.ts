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
  { key: "receptionist", label: "AI Receptionist", icon: Bot, built: false },
  { key: "live-calls", label: "Live Calls", icon: PhoneCall, built: false },
  { key: "call-history", label: "Call History", icon: History, built: false },
  { key: "appointments", label: "Appointments", icon: CalendarDays, built: false },
  { key: "customers", label: "Customers", icon: Contact, built: false },
  { key: "leads", label: "Leads", icon: Target, built: false },
  { key: "knowledge-base", label: "Knowledge Base", icon: BookOpen, built: false },
  { key: "phone-numbers", label: "Phone Numbers", icon: Phone, built: false },
  { key: "analytics", label: "Analytics", icon: Activity, built: false },
  { key: "team", label: "Team", icon: Users, built: false },
  { key: "billing", label: "Billing", icon: CreditCard, built: false },
  { key: "settings", label: "Settings", icon: Settings, built: false },
];

export const hrefFor = (item: NavItem) => (item.key ? `/dashboard/${item.key}` : "/dashboard");
