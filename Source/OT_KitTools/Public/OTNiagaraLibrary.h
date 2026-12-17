// Copyright (c) 2026 DPD Studio. MIT License, see LICENSE.
#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "OTNiagaraLibrary.generated.h"
class UNiagaraSystem;
class UNiagaraScript;
class UMaterialInterface;
/** OpenTide: editor-time Niagara graph edits (add modules to simulation stages, link module inputs to User parameters). */
class UStaticMesh;

UCLASS()
class OT_KITTOOLS_API UOTNiagaraLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:
	/** Text dump: emitters, simulation stages (with their properties), ordered modules per stage and each module's inputs. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString DescribeSystemStages(UNiagaraSystem* System);
	/** Add a module script to a simulation stage (matched by substring of emitter name / stage name). Index -1 = end. Returns the new node's function name, or "FAIL ...". */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString AddModuleToStage(UNiagaraSystem* System, const FString& EmitterSub, const FString& StageSub, UNiagaraScript* Module, int32 Index = -1);
	/** Link a module input (e.g. "GoalWaterHeight") on function node FunctionName to a parameter (e.g. "User.OT_WaveH"); creates the User parameter if missing. Returns "ok ..." or "FAIL ...". */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString LinkModuleInput(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName, const FString& InputName, const FString& ParameterName);
	/** Set a module input to a literal (pin default string, e.g. "1.5", "true"). */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString SetModuleInputLiteral(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName, const FString& InputName, const FString& Value);
	/** v0.3: dump modules (+inputs, overrides) of the emitter/particle spawn+update scripts of every emitter, plus renderers. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString DescribeEmitterScripts(UNiagaraSystem* System);
	/** v0.3: add a module to EmitterSpawn / EmitterUpdate / ParticleSpawn / ParticleUpdate. Returns function name or FAIL. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString AddModuleToScript(UNiagaraSystem* System, const FString& EmitterSub, const FString& Usage, UNiagaraScript* Module, int32 Index = -1);
	/** v0.3: like SetModuleInputLiteral but first removes a dynamic-input/link override. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString SetModuleInputLiteralForce(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName, const FString& InputName, const FString& Value);
	/** v0.3: enable/disable a module node. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString SetModuleEnabled(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName, bool bEnabled);
	/** v0.3: set the material of every sprite/mesh-less renderer on the emitter (sprite + ribbon). */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString SetRendererMaterial(UNiagaraSystem* System, const FString& EmitterSub, UMaterialInterface* Material);
	/** v0.4: set a static-switch pin on a module node (e.g. EmitterState "Loop Behavior" = "Infinite"). Enum values matched by display or internal name. Returns ok + the enum's options on failure. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString SetModuleStaticSwitch(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName, const FString& PinName, const FString& Value);
	/** v0.4: list static-switch pins of a module node with current values (and enum options). */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString DescribeModuleSwitches(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName);
	/** v0.5: set which Niagara parameter a Sequencer Niagara parameter track animates (Python can't: Parameter is not editable).
	 *  Track = MovieSceneNiagaraFloat/Vector/ColorParameterTrack; Name e.g. "User.OT_SrcOrigin"; Type float|vec2|vec3|vec4|color. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString SetNiagaraTrackParameter(UObject* Track, const FString& Name, const FString& Type);
	/** v0.6: add a Mesh Renderer (mesh + optional override material) to an emitter; optionally disable its sprite/ribbon renderers. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString AddMeshRenderer(UNiagaraSystem* System, const FString& EmitterSub, UStaticMesh* Mesh, UMaterialInterface* Material, bool bDisableOtherRenderers);
	/** v0.6: set any renderer property from text (UE ImportText format) on renderers whose class name contains ClassSub. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static FString SetRendererPropertyText(UNiagaraSystem* System, const FString& EmitterSub, const FString& ClassSub, const FString& Property, const FString& Value);
	/** Request compile, wait, mark dirty. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Niagara")
	static bool CompileSystem(UNiagaraSystem* System);
};
