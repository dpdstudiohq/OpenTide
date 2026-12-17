// Copyright (c) 2026 DPD Studio. MIT License, see LICENSE.
using UnrealBuildTool;
public class OT_KitTools : ModuleRules
{
	public OT_KitTools(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "Landscape", "Niagara", "NiagaraCore" });
		PrivateDependencyModuleNames.AddRange(new string[] { "UnrealEd", "ImageWrapper", "NiagaraEditor", "GraphEditor", "MovieScene", "MovieSceneTracks" });
	}
}
