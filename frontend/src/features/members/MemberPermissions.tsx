import { useEffect, useState } from "react";
import { ApiError } from "../../api/client";
import { Button } from "../../components/Button";
import { Drawer } from "../../components/Drawer";
import { useToast } from "../../components/Toast";
import { useMemberPermissions, usePermissionCatalogue, useSetMemberPermissions, type Member } from "./api";

/** Permissions of one person (US-26): start from their role, then give or take away single
 *  permissions. A tick that differs from the role is a change, tagged so it can't be missed.
 *  The server refuses what the owner may not hand out (own permissions, Owner rights). */
export function MemberPermissions({
  workspaceId,
  member,
  onClose,
}: {
  workspaceId: string;
  member: Member;
  onClose: () => void;
}) {
  const catalogue = usePermissionCatalogue();
  const current = useMemberPermissions(workspaceId, member.user.id);
  const save = useSetMemberPermissions(workspaceId, member.user.id);
  const toast = useToast();
  const [effective, setEffective] = useState<Set<string> | null>(null);

  useEffect(() => {
    if (current.data) setEffective(new Set(current.data.effective));
  }, [current.data]);

  const role = new Set(current.data?.role_permissions ?? []);
  const checked = effective ?? role;
  const grants = [...checked].filter((name) => !role.has(name));
  const revokes = [...role].filter((name) => !checked.has(name));
  const groups = [...new Set(catalogue.data?.map((p) => p.group) ?? [])];

  const toggle = (name: string) => {
    const next = new Set(checked);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    setEffective(next);
  };

  return (
    <Drawer
      open
      title={`Permissions of ${member.user.full_name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={() => setEffective(new Set(role))} disabled={grants.length + revokes.length === 0}>
            Back to role
          </Button>
          <Button
            variant="primary"
            loading={save.isPending}
            onClick={() =>
              save.mutate(
                { grants, revokes },
                {
                  onSuccess: () => {
                    toast(`Permissions of ${member.user.full_name} saved.`, "success");
                    onClose();
                  },
                  onError: (error) =>
                    toast(error instanceof ApiError ? error.message : "The permissions could not be saved.", "error"),
                },
              )
            }
          >
            Save permissions
          </Button>
        </>
      }
    >
      <p className="muted">
        Role: <strong>{member.role.name}</strong>. Tick to give a permission, untick to take it away; only the
        differences from the role are stored.
      </p>
      {current.isLoading && <p className="muted">Loading…</p>}
      {groups.map((group) => (
        <fieldset key={group} className="perm-group">
          <legend>{group}</legend>
          {catalogue.data
            ?.filter((p) => p.group === group)
            .map((p) => {
              const diff = checked.has(p.name) !== role.has(p.name);
              return (
                <label key={p.name} className={`perm-row${diff ? " perm-changed" : ""}`}>
                  <input
                    type="checkbox"
                    checked={checked.has(p.name)}
                    disabled={p.name === "workspace.manage"}
                    onChange={() => toggle(p.name)}
                  />{" "}
                  <span className="mono">{p.name}</span>
                  {diff && (
                    <span className={`tag ${checked.has(p.name) ? "tag-given" : "tag-taken"}`}>
                      {checked.has(p.name) ? "Given" : "Taken away"}
                    </span>
                  )}
                  <span className="muted small perm-desc">{p.description}</span>
                </label>
              );
            })}
        </fieldset>
      ))}
    </Drawer>
  );
}
