from pathlib import Path
from app.mcp.core import MCPTool, MCPParameterDef, MCPResponse

class SkillLoadExecutor:
    def __init__(self, root):
        self.skills = {}
        folder = Path(root).resolve()
        if folder.is_dir():
            for file in sorted(folder.glob('*/SKILL.md')):
                resolved = file.resolve()
                if not resolved.is_relative_to(folder) or resolved.stat().st_size > 64000:
                    continue
                self.skills[file.parent.name] = resolved.read_text(encoding='utf-8')
        self.tool = MCPTool('skill_load', '按需加载任务指导。可用技能：'+', '.join(self.skills), {
            'name': MCPParameterDef('技能名称', required=True, enum_values=list(self.skills)),
        }, require_user_id=False)
    async def execute(self, request):
        name = request.arguments.get('name')
        if name not in self.skills:
            return MCPResponse.error('skill_load','NOT_FOUND','技能不存在')
        return MCPResponse.ok('skill_load', self.skills[name])
