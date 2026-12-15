import json
import logging
from typing import Dict, List, Optional

from ..config import Config
from ..google_clients import api_client
from ..operations import OperationStore, create_backup


def create_script_project_handler(
    config: Config, logger: logging.Logger, title: str, parent_id: Optional[str] = None
) -> str:
    try:
        service = api_client(config, 'script', 'v1')

        request = {"title": title}
        if parent_id:
            request["parentId"] = parent_id

        response = service.projects().create(body=request).execute()
        script_id = response.get("scriptId")
        return (
            f"Script created: {response.get('title')} "
            f"(ID: {script_id})\n"
            f"URL: https://script.google.com/d/{script_id}/edit"
        )
    except Exception as e:
        return f"Error creating script: {str(e)}"


def get_script_content_handler(config: Config, logger: logging.Logger, script_id: str) -> str:
    try:
        service = api_client(config, 'script', 'v1')

        content = service.projects().getContent(scriptId=script_id).execute()
        files = content.get("files", [])

        output = f"Script Content ({script_id}):\n"
        for file in files:
            output += f"\n--- File: {file.get('name')} ({file.get('type')}) ---\n"
            output += file.get("source", "")

        return output
    except Exception as e:
        return f"Error reading script content: {str(e)}"


def prepare_script_update_handler(
    config: Config, logger: logging.Logger, script_id: str, files: List[Dict[str, str]]
) -> str:
    """STEP 1: Prepare script update with backup."""
    try:
        store = OperationStore(config)
        store.cleanup()

        service = api_client(config, 'script', 'v1')

        # Get current content for backup
        current_content = service.projects().getContent(scriptId=script_id).execute()
        current_files = current_content.get("files", [])

        # Store the staged operation on disk so a restart does not lose it.
        op_id = store.create(
            {
                "type": "script_update",
                "script_id": script_id,
                "backup": current_files,
                "new_files": files,
            }
        )

        # Analyze changes for a clear preview
        old_files = {f["name"]: f for f in current_files}
        new_files = {f["name"]: f for f in files}

        changes = []
        for name in new_files:
            if name not in old_files:
                changes.append(f"  + NEW: {name}")
            else:
                old_lines = old_files[name].get("source", "").count("\n")
                new_lines = new_files[name].get("source", "").count("\n")
                diff = new_lines - old_lines
                changes.append(f"  ~ MODIFIED: {name} ({diff:+d} lines)")

        for name in old_files:
            if name not in new_files:
                changes.append(f"  - DELETED: {name}")

        result = f"📋 Script Update Prepared (Operation ID: {op_id})\n\n"
        result += f"Script ID: {script_id}\n"
        result += f"Backup created: {len(current_files)} file(s)\n\n"
        result += "📊 Changes:\n" + "\n".join(changes) + "\n\n"
        minutes = max(1, store.ttl_seconds // 60)
        result += f"⏰ Operation expires in: {minutes} minutes\n\n"
        result += f"✅ To execute: execute_operation(operation_id='{op_id}')\n"
        result += f"❌ To cancel: cancel_operation(operation_id='{op_id}')"

        logger.info("Script update prepared: %s for %s", op_id, script_id)
        return result

    except Exception as e:
        logger.error("Error preparing script update: %s", str(e))
        return f"Error preparing update: {str(e)}"


def execute_operation_handler(config: Config, logger: logging.Logger, operation_id: str) -> str:
    """STEP 2: Execute a prepared operation."""
    store = OperationStore(config)
    # claim() removes the record atomically: two concurrent calls cannot both run it.
    op = store.claim(operation_id)
    if op is None:
        return f"Error: Operation {operation_id} not found or expired"

    try:

        if op["type"] == "script_update":
            service = api_client(config, 'script', 'v1')

            # Create backup file before applying changes
            backup_data = {
                "script_id": op["script_id"],
                "files": op["backup"],
            }
            backup_path = create_backup(
                backup_data, "script", op["script_id"], config.backup_dir, logger
            )

            # Execute update
            request = {"files": op["new_files"]}
            service.projects().updateContent(
                scriptId=op["script_id"], body=request
            ).execute()

            logger.info(
                "Script updated: %s (backup: %s)", op["script_id"], backup_path
            )

            return (
                "✅ Script updated successfully!\n\n"
                "📊 Results:\n"
                f"  • Files updated: {len(op['new_files'])}\n"
                f"  • Script ID: {op['script_id']}\n\n"
                "💾 Backup saved to:\n"
                f"   {backup_path}\n\n"
                "🔄 To rollback: restore_script_backup("
                f"backup_path='{backup_path}')"
            )

        return f"Error: Unknown operation type: {op['type']}"

    except Exception as e:
        # The update did not happen: put the operation back so it can be retried.
        store.restore(op)
        logger.error("Error executing operation %s: %s", operation_id, str(e))
        return f"Error executing operation: {str(e)}"


def cancel_operation_handler(config: Config, logger: logging.Logger, operation_id: str) -> str:
    """Cancel a prepared operation."""
    store = OperationStore(config)
    if store.get(operation_id) is not None and store.delete(operation_id):
        logger.info("Operation cancelled: %s", operation_id)
        return f"✅ Operation {operation_id} cancelled"

    return f"Error: Operation {operation_id} not found"


def restore_script_backup_handler(
    config: Config, logger: logging.Logger, backup_path: str
) -> str:
    """Restore script from backup file."""
    try:
        import json
        import os
        from pathlib import Path

        backup_root = getattr(config, "backup_dir", "") or ""
        if not backup_root:
            return "Error: backup_dir is not configured; refusing to read an arbitrary backup file."
        candidate = Path(backup_path).expanduser().resolve()
        root = Path(backup_root).expanduser().resolve()
        if not candidate.is_relative_to(root):
            return (
                f"Error: backup_path must be inside backup_dir ({root}); "
                "refusing to read an arbitrary local file."
            )

        if not os.path.exists(candidate):
            return f"Error: Backup file not found: {backup_path}"

        with open(candidate, "r", encoding="utf-8") as f:
            backup_data = json.load(f)

        # New format: {"script_id": "...", "files": [...]}
        # Old format (fallback): plain list of files, script_id parsed from filename
        if isinstance(backup_data, dict) and "script_id" in backup_data:
            script_id = backup_data["script_id"]
            files = backup_data["files"]
        elif isinstance(backup_data, list):
            # Legacy fallback: extract script_id from filename
            filename = os.path.basename(backup_path)
            parts = filename.split("_")
            if len(parts) < 3:
                return "Error: Invalid backup: missing script_id in data and filename"
            script_id = parts[2]
            files = backup_data
        else:
            return "Error: Invalid backup format"

        service = api_client(config, 'script', 'v1')

        request = {"files": files}
        service.projects().updateContent(scriptId=script_id, body=request).execute()

        logger.info("Script restored from backup: %s <- %s", script_id, backup_path)
        return f"✅ Script {script_id} restored from backup successfully!"

    except Exception as e:
        logger.error("Error restoring backup: %s", str(e))
        return f"Error restoring backup: {str(e)}"

def format_script_response(function_name: str, response: dict) -> str:
    """Render an Apps Script ``scripts.run`` response (pure, unit-testable)."""
    error = response.get("error")
    if error is not None:
        message = error.get("message") or "Apps Script execution failed"
        lines = [f"Error: {message}"]
        for detail in error.get("details") or []:
            if isinstance(detail, dict):
                for frame in detail.get("scriptStackTraceElements") or []:
                    lines.append(
                        f"  at {frame.get('function')} (line {frame.get('lineNumber')})"
                    )
        return "\n".join(lines)

    result = response.get("result")
    rendered = (
        json.dumps(result, indent=2, ensure_ascii=False)
        if result is not None
        else "(no return value)"
    )
    if len(rendered) > 4000:
        rendered = rendered[:4000].rstrip() + "… (truncated)"

    return f"Executed {function_name}:\n{rendered}"

def script_run_function_handler(
    config: Config,
    logger: logging.Logger,
    script_id: str,
    function_name: str,
    parameters: Optional[List] = None,
    dev_mode: bool = True,
) -> str:
    """Run a function from an Apps Script project that is deployed as an API executable."""
    try:
        if not script_id or not function_name:
            return "Error: script_id and function_name are required."

        service = api_client(config, 'script', 'v1')

        body = {
            "function": function_name,
            "parameters": parameters or [],
            "devMode": bool(dev_mode),
        }
        response = service.scripts().run(scriptId=script_id, body=body).execute()

        logger.info("Script function executed: %s.%s", script_id, function_name)
        return format_script_response(function_name, response)
    except Exception as e:
        logger.error("Error running script function %s: %s", function_name, str(e))
        return f"Error running script function: {str(e)}"


def list_deployments_handler(
    config: Config, logger: logging.Logger, script_id: str
) -> str:
    try:
        if not script_id:
            return "Error: script_id is required."

        service = api_client(config, 'script', 'v1')
        result = service.projects().deployments().list(scriptId=script_id).execute()
        deployments = result.get("deployments", [])
        if not deployments:
            return "No deployments for this script."

        lines = [f"Deployments ({len(deployments)}):"]
        for item in deployments:
            config_info = item.get("deploymentConfig") or {}
            entry = item.get("entryPoint") or {}
            lines.append(
                f"- {item.get('deploymentId')} · "
                f"{config_info.get('description') or entry.get('entryPointType') or '—'} · "
                f"version {config_info.get('versionNumber', '—')}"
            )
        return "\n".join(lines)
    except Exception as e:
        return f"Error listing deployments: {str(e)}"


def create_deployment_handler(
    config: Config,
    logger: logging.Logger,
    script_id: str,
    description: str = "",
    version_number: int = 0,
) -> str:
    try:
        if not script_id:
            return "Error: script_id is required."

        service = api_client(config, 'script', 'v1')
        version = int(version_number or 0)
        if not version:
            versions = (
                service.projects()
                .versions()
                .list(scriptId=script_id, pageSize=1)
                .execute()
                .get("versions", [])
            )
            if not versions:
                return (
                    "Error: this project has no saved versions yet — create a "
                    "version in the Apps Script editor first, or pass version_number."
                )
            version = int(versions[0].get("versionNumber", 0))

        deployment = (
            service.projects()
            .deployments()
            .create(
                scriptId=script_id,
                body={
                    "deploymentConfig": {
                        "scriptId": script_id,
                        "versionNumber": version,
                        "manifestFileName": "appsscript",
                        "description": description,
                    }
                },
            )
            .execute()
        )
        logger.info("Deployment created for %s", script_id)
        return (
            f"Deployment created: {deployment.get('deploymentId')} "
            f"(version {version})."
        )
    except Exception as e:
        return f"Error creating deployment: {str(e)}"


def update_deployment_handler(
    config: Config,
    logger: logging.Logger,
    script_id: str,
    deployment_id: str,
    version_number: int = 0,
    description: str = "",
) -> str:
    try:
        if not script_id or not deployment_id:
            return "Error: script_id and deployment_id are required."

        service = api_client(config, 'script', 'v1')
        version = int(version_number or 0)
        if not version:
            versions = (
                service.projects()
                .versions()
                .list(scriptId=script_id, pageSize=1)
                .execute()
                .get("versions", [])
            )
            if not versions:
                return "Error: this project has no saved versions yet."
            version = int(versions[0].get("versionNumber", 0))

        updated = (
            service.projects()
            .deployments()
            .update(
                scriptId=script_id,
                deploymentId=deployment_id,
                body={
                    "deploymentConfig": {
                        "scriptId": script_id,
                        "versionNumber": version,
                        "manifestFileName": "appsscript",
                        "description": description,
                    }
                },
            )
            .execute()
        )
        logger.info("Deployment %s updated to version %s", deployment_id, version)
        return (
            f"Deployment {updated.get('deploymentId')} updated to version {version}."
        )
    except Exception as e:
        return f"Error updating deployment: {str(e)}"
