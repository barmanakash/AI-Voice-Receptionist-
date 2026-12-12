"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { LogOut, Menu as MenuIcon, Moon, Sun } from "lucide-react";
import AppBar from "@mui/material/AppBar";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import List from "@mui/material/List";
import ListItemButton from "@mui/material/ListItemButton";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Toolbar from "@mui/material/Toolbar";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useColorScheme, useTheme } from "@mui/material/styles";
import useMediaQuery from "@mui/material/useMediaQuery";
import { api, authRequest } from "@/lib/api";
import { NAV_ITEMS, hrefFor } from "@/lib/nav";
import type { Me } from "@/lib/types";

const DRAWER_WIDTH = 248;

const ROLE_LABELS: Record<string, string> = {
  business_owner: "Owner",
  business_admin: "Admin",
  receptionist_manager: "Receptionist manager",
  staff: "Staff",
};

export default function DashboardLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();
  const theme = useTheme();
  const isDesktop = useMediaQuery(theme.breakpoints.up("md"));
  const { mode, systemMode, setMode } = useColorScheme();
  const [mobileOpen, setMobileOpen] = useState(false);

  const { data: me } = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/auth/me") });

  const effectiveMode = mode === "system" ? systemMode : mode;
  const toggleMode = () => setMode(effectiveMode === "dark" ? "light" : "dark");

  const signOut = async () => {
    await authRequest("logout").catch(() => undefined);
    queryClient.clear();
    router.replace("/login");
    router.refresh();
  };

  const drawerContent = (
    <Box sx={{ height: "100%", display: "flex", flexDirection: "column" }}>
      <Toolbar>
        <Typography variant="subtitle1" fontWeight={700} noWrap>
          AI Voice Receptionist
        </Typography>
      </Toolbar>
      <List sx={{ px: 1 }}>
        {NAV_ITEMS.map((item) => {
          const href = hrefFor(item);
          const selected = item.key === "" ? pathname === "/dashboard" : pathname === href;
          const Icon = item.icon;
          return (
            <ListItemButton
              key={item.key || "overview"}
              component={Link}
              href={href}
              selected={selected}
              onClick={() => setMobileOpen(false)}
              sx={{ borderRadius: 2, mb: 0.25 }}
            >
              <ListItemIcon sx={{ minWidth: 36 }}>
                <Icon size={18} />
              </ListItemIcon>
              <ListItemText primary={item.label} slotProps={{ primary: { variant: "body2" } }} />
              {!item.built && <Chip label="Soon" size="small" variant="outlined" />}
            </ListItemButton>
          );
        })}
      </List>
    </Box>
  );

  return (
    <Box sx={{ display: "flex", minHeight: "100vh", bgcolor: "background.default" }}>
      <AppBar
        position="fixed"
        color="inherit"
        elevation={0}
        sx={{
          width: { md: `calc(100% - ${DRAWER_WIDTH}px)` },
          ml: { md: `${DRAWER_WIDTH}px` },
          borderBottom: 1,
          borderColor: "divider",
        }}
      >
        <Toolbar>
          {!isDesktop && (
            <IconButton edge="start" onClick={() => setMobileOpen(true)} aria-label="Open menu" sx={{ mr: 1 }}>
              <MenuIcon size={20} />
            </IconButton>
          )}
          <Box sx={{ flexGrow: 1, minWidth: 0 }}>
            <Typography variant="subtitle1" fontWeight={700} noWrap>
              {me?.organization.name ?? " "}
            </Typography>
          </Box>
          {me && (
            <Chip
              label={ROLE_LABELS[me.role] ?? me.role}
              size="small"
              sx={{ mr: 1, display: { xs: "none", sm: "inline-flex" } }}
            />
          )}
          <Tooltip title={effectiveMode === "dark" ? "Switch to light theme" : "Switch to dark theme"}>
            <IconButton onClick={toggleMode} aria-label="Toggle theme">
              {effectiveMode === "dark" ? <Sun size={18} /> : <Moon size={18} />}
            </IconButton>
          </Tooltip>
          <Tooltip title="Sign out">
            <IconButton onClick={signOut} aria-label="Sign out">
              <LogOut size={18} />
            </IconButton>
          </Tooltip>
        </Toolbar>
      </AppBar>

      <Box component="nav" sx={{ width: { md: DRAWER_WIDTH }, flexShrink: { md: 0 } }}>
        <Drawer
          variant="temporary"
          open={mobileOpen}
          onClose={() => setMobileOpen(false)}
          ModalProps={{ keepMounted: true }}
          sx={{ display: { xs: "block", md: "none" }, "& .MuiDrawer-paper": { width: DRAWER_WIDTH } }}
        >
          {drawerContent}
        </Drawer>
        <Drawer
          variant="permanent"
          open
          sx={{
            display: { xs: "none", md: "block" },
            "& .MuiDrawer-paper": { width: DRAWER_WIDTH, boxSizing: "border-box" },
          }}
        >
          {drawerContent}
        </Drawer>
      </Box>

      <Box component="main" sx={{ flexGrow: 1, minWidth: 0, p: { xs: 2, sm: 3 } }}>
        <Toolbar />
        {children}
      </Box>
    </Box>
  );
}
