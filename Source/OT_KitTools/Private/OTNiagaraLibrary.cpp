// Copyright (c) 2026 DPD Studio. MIT License, see LICENSE.
#include "OTNiagaraLibrary.h"
#include "NiagaraSystem.h"
#include "NiagaraEmitter.h"
#include "NiagaraEmitterHandle.h"
#include "NiagaraScript.h"
#include "NiagaraSimulationStageBase.h"
#include "NiagaraScriptSource.h"
#include "NiagaraGraph.h"
#include "NiagaraNodeOutput.h"
#include "NiagaraNodeFunctionCall.h"
#include "NiagaraParameterMapHistory.h"
#include "EdGraphSchema_Niagara.h"
#include "ViewModels/Stack/NiagaraStackGraphUtilities.h"
#include "ViewModels/Stack/NiagaraParameterHandle.h"
#include "NiagaraSpriteRendererProperties.h"
#include "NiagaraRibbonRendererProperties.h"
#include "Materials/MaterialInterface.h"
#include "MovieScene/Parameters/MovieSceneNiagaraParameterTrack.h"
#include "NiagaraTypes.h"
#include "MovieScene/Parameters/MovieSceneNiagaraVectorParameterTrack.h"
#include "NiagaraMeshRendererProperties.h"
#include "Engine/StaticMesh.h"

namespace OTNiag
{
	static UNiagaraGraph* EmitterGraph(const FNiagaraEmitterHandle& H)
	{
		FVersionedNiagaraEmitterData* D = H.GetEmitterData();
		if (!D) return nullptr;
		UNiagaraScriptSource* Src = Cast<UNiagaraScriptSource>(D->GraphSource);
		return Src ? Src->NodeGraph : nullptr;
	}
	static const FNiagaraEmitterHandle* FindHandle(UNiagaraSystem* S, const FString& Sub)
	{
		if (!S) return nullptr;
		for (const FNiagaraEmitterHandle& H : S->GetEmitterHandles()) if (Sub.IsEmpty() || H.GetName().ToString().Contains(Sub)) return &H;
		return nullptr;
	}
	static bool IsParamMapPin(const UEdGraphPin* P)
	{
		return P && UEdGraphSchema_Niagara::PinToTypeDefinition(P) == FNiagaraTypeDefinition::GetParameterMapDef();
	}
	/** Modules feeding an output node, in execution order (walk the parameter-map chain upstream). */
	static void OrderedModules(UNiagaraNodeOutput* Out, TArray<UNiagaraNodeFunctionCall*>& OutMods)
	{
		UEdGraphNode* Cur = Out;
		for (int32 Guard = 0; Cur && Guard < 512; ++Guard)
		{
			UEdGraphNode* Prev = nullptr;
			for (UEdGraphPin* P : Cur->Pins)
				if (P->Direction == EGPD_Input && IsParamMapPin(P) && P->LinkedTo.Num() > 0) { Prev = P->LinkedTo[0]->GetOwningNode(); break; }
			if (UNiagaraNodeFunctionCall* F = Cast<UNiagaraNodeFunctionCall>(Prev)) OutMods.Insert(F, 0);
			Cur = Prev;
		}
	}
	static UNiagaraNodeFunctionCall* FindFunction(UNiagaraGraph* G, const FString& Name)
	{
		if (!G) return nullptr;
		TArray<UNiagaraNodeFunctionCall*> All; G->GetNodesOfClass(All);
		for (UNiagaraNodeFunctionCall* F : All) if (F->GetFunctionName() == Name) return F;
		return nullptr;
	}
	static bool FindInput(UNiagaraNodeFunctionCall* F, const FString& InputName, FNiagaraVariable& OutVar)
	{
		TArray<FNiagaraVariable> Ins;
		FNiagaraStackGraphUtilities::GetStackFunctionInputs(*F, Ins, FCompileConstantResolver(), FNiagaraStackGraphUtilities::ENiagaraGetStackFunctionInputPinsOptions::ModuleInputsOnly);
		for (const FNiagaraVariable& V : Ins)
		{
			FString N = V.GetName().ToString(); FString Short = N; Short.RemoveFromStart(TEXT("Module."));
			if (N == InputName || Short == InputName) { OutVar = V; return true; }
		}
		return false;
	}
	static bool UsageFromName(const FString& U, ENiagaraScriptUsage& Out)
	{
		if (U == TEXT("EmitterSpawn")) Out = ENiagaraScriptUsage::EmitterSpawnScript;
		else if (U == TEXT("EmitterUpdate")) Out = ENiagaraScriptUsage::EmitterUpdateScript;
		else if (U == TEXT("ParticleSpawn")) Out = ENiagaraScriptUsage::ParticleSpawnScript;
		else if (U == TEXT("ParticleUpdate")) Out = ENiagaraScriptUsage::ParticleUpdateScript;
		else return false;
		return true;
	}
	static void DumpModules(UNiagaraNodeOutput* Out, FString& R)
	{
		TArray<UNiagaraNodeFunctionCall*> Mods; OrderedModules(Out, Mods);
		for (UNiagaraNodeFunctionCall* F : Mods)
		{
			R += FString::Printf(TEXT("    MODULE %s [%s] enabled=%d\n"), *F->GetFunctionName(), F->FunctionScript ? *F->FunctionScript->GetPathName() : TEXT("-"), F->IsNodeEnabled() ? 1 : 0);
			TArray<FNiagaraVariable> Ins;
			FNiagaraStackGraphUtilities::GetStackFunctionInputs(*F, Ins, FCompileConstantResolver(), FNiagaraStackGraphUtilities::ENiagaraGetStackFunctionInputPinsOptions::ModuleInputsOnly);
			for (const FNiagaraVariable& V : Ins) R += FString::Printf(TEXT("      in %s : %s\n"), *V.GetName().ToString(), *V.GetType().GetName());
			for (UEdGraphPin* P : F->Pins)
			{
				if (P->Direction != EGPD_Input || !IsParamMapPin(P) || P->LinkedTo.Num() == 0) continue;
				UEdGraphNode* Ov = P->LinkedTo[0]->GetOwningNode();
				if (!Ov || !Ov->GetClass()->GetName().Contains(TEXT("ParameterMapSet"))) break;
				const FString Pre = F->GetFunctionName() + TEXT(".");
				for (UEdGraphPin* OP : Ov->Pins)
				{
					if (OP->Direction != EGPD_Input || !OP->PinName.ToString().StartsWith(Pre)) continue;
					FString What = OP->LinkedTo.Num() ? FString::Printf(TEXT("<- %s '%s'"), *OP->LinkedTo[0]->GetOwningNode()->GetClass()->GetName(), *OP->LinkedTo[0]->GetOwningNode()->GetNodeTitle(ENodeTitleType::ListView).ToString()) : FString::Printf(TEXT("= %s"), *OP->DefaultValue);
					R += FString::Printf(TEXT("      ov %s %s\n"), *OP->PinName.ToString(), *What.Left(200));
				}
				break;
			}
		}
	}
}

FString UOTNiagaraLibrary::DescribeSystemStages(UNiagaraSystem* System)
{
	if (!System) return TEXT("FAIL no system");
	FString R;
	for (const FNiagaraEmitterHandle& H : System->GetEmitterHandles())
	{
		R += FString::Printf(TEXT("EMITTER %s\n"), *H.GetName().ToString());
		FVersionedNiagaraEmitterData* D = H.GetEmitterData(); UNiagaraGraph* G = OTNiag::EmitterGraph(H);
		if (!D || !G) { R += TEXT("  (no data/graph)\n"); continue; }
		for (UNiagaraSimulationStageBase* St : D->GetSimulationStages())
		{
			if (!St) continue;
			R += FString::Printf(TEXT("  STAGE %s class=%s\n"), *St->SimulationStageName.ToString(), *St->GetClass()->GetName());
			for (TFieldIterator<FProperty> It(St->GetClass()); It; ++It)
			{
				FString V; It->ExportTextItem_Direct(V, It->ContainerPtrToValuePtr<void>(St), nullptr, St, PPF_None);
				if (V.Len() > 160) V = V.Left(160);
				R += FString::Printf(TEXT("    .%s=%s\n"), *It->GetName(), *V);
			}
			UNiagaraNodeOutput* Out = St->Script ? G->FindEquivalentOutputNode(ENiagaraScriptUsage::ParticleSimulationStageScript, St->Script->GetUsageId()) : nullptr;
			if (!Out) { R += TEXT("    (no output node)\n"); continue; }
			TArray<UNiagaraNodeFunctionCall*> Mods; OTNiag::OrderedModules(Out, Mods);
			for (UNiagaraNodeFunctionCall* F : Mods)
			{
				R += FString::Printf(TEXT("    MODULE %s [%s] enabled=%d\n"), *F->GetFunctionName(), F->FunctionScript ? *F->FunctionScript->GetPathName() : TEXT("-"), F->IsNodeEnabled() ? 1 : 0);
				TArray<FNiagaraVariable> Ins;
				FNiagaraStackGraphUtilities::GetStackFunctionInputs(*F, Ins, FCompileConstantResolver(), FNiagaraStackGraphUtilities::ENiagaraGetStackFunctionInputPinsOptions::ModuleInputsOnly);
				for (const FNiagaraVariable& V : Ins) R += FString::Printf(TEXT("      in %s : %s\n"), *V.GetName().ToString(), *V.GetType().GetName());
				// overrides: pins on the upstream ParameterMapSet named "<FunctionName>.<Input>"
				for (UEdGraphPin* P : F->Pins)
				{
					if (P->Direction != EGPD_Input || !OTNiag::IsParamMapPin(P) || P->LinkedTo.Num() == 0) continue;
					UEdGraphNode* Ov = P->LinkedTo[0]->GetOwningNode();
					if (!Ov || !Ov->GetClass()->GetName().Contains(TEXT("ParameterMapSet"))) break;
					const FString Pre = F->GetFunctionName() + TEXT(".");
					for (UEdGraphPin* OP : Ov->Pins)
					{
						if (OP->Direction != EGPD_Input || !OP->PinName.ToString().StartsWith(Pre)) continue;
						FString What = OP->LinkedTo.Num() ? FString::Printf(TEXT("<- %s '%s' pin %s"), *OP->LinkedTo[0]->GetOwningNode()->GetClass()->GetName(), *OP->LinkedTo[0]->GetOwningNode()->GetNodeTitle(ENodeTitleType::ListView).ToString(), *OP->LinkedTo[0]->PinName.ToString()) : FString::Printf(TEXT("= %s"), *OP->DefaultValue);
						R += FString::Printf(TEXT("      ov %s %s\n"), *OP->PinName.ToString(), *What.Left(200));
					}
					break;
				}
			}
		}
	}
	return R;
}

FString UOTNiagaraLibrary::AddModuleToStage(UNiagaraSystem* System, const FString& EmitterSub, const FString& StageSub, UNiagaraScript* Module, int32 Index)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	if (!H || !Module) return TEXT("FAIL no emitter/module");
	FVersionedNiagaraEmitterData* D = H->GetEmitterData(); UNiagaraGraph* G = OTNiag::EmitterGraph(*H);
	if (!D || !G) return TEXT("FAIL no emitter data/graph");
	for (UNiagaraSimulationStageBase* St : D->GetSimulationStages())
	{
		if (!St || !St->SimulationStageName.ToString().Contains(StageSub) || !St->Script) continue;
		UNiagaraNodeOutput* Out = G->FindEquivalentOutputNode(ENiagaraScriptUsage::ParticleSimulationStageScript, St->Script->GetUsageId());
		if (!Out) return TEXT("FAIL stage has no output node");
		G->Modify();
		UNiagaraNodeFunctionCall* F = FNiagaraStackGraphUtilities::AddScriptModuleToStack(Module, *Out, Index);
		if (!F) return TEXT("FAIL AddScriptModuleToStack returned null");
		G->NotifyGraphChanged(); System->MarkPackageDirty();
		return F->GetFunctionName();
	}
	return TEXT("FAIL stage not found");
}

FString UOTNiagaraLibrary::LinkModuleInput(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName, const FString& InputName, const FString& ParameterName)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	UNiagaraGraph* G = H ? OTNiag::EmitterGraph(*H) : nullptr;
	UNiagaraNodeFunctionCall* F = OTNiag::FindFunction(G, FunctionName);
	if (!F) return TEXT("FAIL function node not found");
	FNiagaraVariable In;
	if (!OTNiag::FindInput(F, InputName, In)) return TEXT("FAIL input not found");
	FNiagaraVariableBase Linked(In.GetType(), FName(*ParameterName));
	if (ParameterName.StartsWith(TEXT("User.")))
	{
		FNiagaraUserRedirectionParameterStore& UP = System->GetExposedParameters();
		FNiagaraVariable UV(In.GetType(), FName(*ParameterName));
		if (UP.IndexOf(UV) == INDEX_NONE) UP.AddParameter(UV, true);
	}
	G->Modify();
	FNiagaraParameterHandle Aliased = FNiagaraParameterHandle::CreateAliasedModuleParameterHandle(FNiagaraParameterHandle(In.GetName()), F);
	UEdGraphPin& Pin = FNiagaraStackGraphUtilities::GetOrCreateStackFunctionInputOverridePin(*F, Aliased, In.GetType(), FGuid(), FGuid());
	if (Pin.LinkedTo.Num() > 0) return TEXT("FAIL input already overridden (linked)");
	TSet<FNiagaraVariableBase> Known; Known.Add(Linked);
	FNiagaraStackGraphUtilities::SetLinkedParameterValueForFunctionInput(Pin, Linked, Known, ENiagaraDefaultMode::FailIfPreviouslyNotSet);
	G->NotifyGraphChanged(); System->MarkPackageDirty();
	return FString::Printf(TEXT("ok %s -> %s (%s)"), *In.GetName().ToString(), *ParameterName, *In.GetType().GetName());
}

FString UOTNiagaraLibrary::SetModuleInputLiteral(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName, const FString& InputName, const FString& Value)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	UNiagaraGraph* G = H ? OTNiag::EmitterGraph(*H) : nullptr;
	UNiagaraNodeFunctionCall* F = OTNiag::FindFunction(G, FunctionName);
	if (!F) return TEXT("FAIL function node not found");
	FNiagaraVariable In;
	if (!OTNiag::FindInput(F, InputName, In)) return TEXT("FAIL input not found");
	G->Modify();
	FNiagaraParameterHandle Aliased = FNiagaraParameterHandle::CreateAliasedModuleParameterHandle(FNiagaraParameterHandle(In.GetName()), F);
	UEdGraphPin& Pin = FNiagaraStackGraphUtilities::GetOrCreateStackFunctionInputOverridePin(*F, Aliased, In.GetType(), FGuid(), FGuid());
	if (Pin.LinkedTo.Num() > 0) return TEXT("FAIL input is linked, not literal");
	Pin.Modify(); Pin.DefaultValue = Value;
	if (UEdGraphNode* N = Pin.GetOwningNode()) N->PinDefaultValueChanged(&Pin);
	G->NotifyGraphChanged(); System->MarkPackageDirty();
	return FString::Printf(TEXT("ok %s = %s (%s)"), *In.GetName().ToString(), *Value, *In.GetType().GetName());
}

bool UOTNiagaraLibrary::CompileSystem(UNiagaraSystem* System)
{
	if (!System) return false;
	System->RequestCompile(false);
	System->WaitForCompilationComplete(true, false);
	System->MarkPackageDirty();
	return true;
}

FString UOTNiagaraLibrary::DescribeEmitterScripts(UNiagaraSystem* System)
{
	if (!System) return TEXT("FAIL no system");
	FString R; const TCHAR* Us[] = { TEXT("EmitterSpawn"), TEXT("EmitterUpdate"), TEXT("ParticleSpawn"), TEXT("ParticleUpdate") };
	for (const FNiagaraEmitterHandle& H : System->GetEmitterHandles())
	{
		FVersionedNiagaraEmitterData* D = H.GetEmitterData(); UNiagaraGraph* G = OTNiag::EmitterGraph(H);
		R += FString::Printf(TEXT("EMITTER %s sim=%d\n"), *H.GetName().ToString(), D ? (int32)D->SimTarget : -1);
		if (!D || !G) { R += TEXT("  (no data/graph)\n"); continue; }
		for (const TCHAR* U : Us)
		{
			ENiagaraScriptUsage Usage; OTNiag::UsageFromName(U, Usage);
			UNiagaraNodeOutput* Out = G->FindEquivalentOutputNode(Usage, FGuid());
			R += FString::Printf(TEXT("  SCRIPT %s%s\n"), U, Out ? TEXT("") : TEXT(" (none)"));
			if (Out) OTNiag::DumpModules(Out, R);
		}
		for (UNiagaraRendererProperties* RP : D->GetRenderers())
		{
			if (!RP) continue;
			FString M = TEXT("-");
			if (UNiagaraSpriteRendererProperties* S = Cast<UNiagaraSpriteRendererProperties>(RP)) M = S->Material ? S->Material->GetPathName() : TEXT("null");
			if (UNiagaraRibbonRendererProperties* Rb = Cast<UNiagaraRibbonRendererProperties>(RP)) M = Rb->Material ? Rb->Material->GetPathName() : TEXT("null");
			R += FString::Printf(TEXT("  RENDERER %s mat=%s\n"), *RP->GetClass()->GetName(), *M);
		}
	}
	return R;
}

FString UOTNiagaraLibrary::AddModuleToScript(UNiagaraSystem* System, const FString& EmitterSub, const FString& Usage, UNiagaraScript* Module, int32 Index)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	if (!H || !Module) return TEXT("FAIL no emitter/module");
	UNiagaraGraph* G = OTNiag::EmitterGraph(*H); if (!G) return TEXT("FAIL no graph");
	ENiagaraScriptUsage U; if (!OTNiag::UsageFromName(Usage, U)) return TEXT("FAIL bad usage");
	UNiagaraNodeOutput* Out = G->FindEquivalentOutputNode(U, FGuid()); if (!Out) return TEXT("FAIL no output node");
	G->Modify();
	UNiagaraNodeFunctionCall* F = FNiagaraStackGraphUtilities::AddScriptModuleToStack(Module, *Out, Index);
	if (!F) return TEXT("FAIL AddScriptModuleToStack returned null");
	G->NotifyGraphChanged(); System->MarkPackageDirty();
	return F->GetFunctionName();
}

FString UOTNiagaraLibrary::SetModuleInputLiteralForce(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName, const FString& InputName, const FString& Value)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	UNiagaraGraph* G = H ? OTNiag::EmitterGraph(*H) : nullptr;
	UNiagaraNodeFunctionCall* F = OTNiag::FindFunction(G, FunctionName);
	if (!F) return TEXT("FAIL function node not found");
	FNiagaraVariable In;
	if (!OTNiag::FindInput(F, InputName, In)) return TEXT("FAIL input not found");
	G->Modify();
	FNiagaraParameterHandle Aliased = FNiagaraParameterHandle::CreateAliasedModuleParameterHandle(FNiagaraParameterHandle(In.GetName()), F);
	UEdGraphPin* Pin = &FNiagaraStackGraphUtilities::GetOrCreateStackFunctionInputOverridePin(*F, Aliased, In.GetType(), FGuid(), FGuid());
	if (Pin->LinkedTo.Num() > 0)
	{
		Pin->BreakAllPinLinks(true);
	}
	Pin->Modify(); Pin->DefaultValue = Value;
	if (UEdGraphNode* N = Pin->GetOwningNode()) N->PinDefaultValueChanged(Pin);
	G->NotifyGraphChanged(); System->MarkPackageDirty();
	return FString::Printf(TEXT("ok %s = %s (%s)"), *In.GetName().ToString(), *Value, *In.GetType().GetName());
}

FString UOTNiagaraLibrary::SetModuleEnabled(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName, bool bEnabled)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	UNiagaraGraph* G = H ? OTNiag::EmitterGraph(*H) : nullptr;
	UNiagaraNodeFunctionCall* F = OTNiag::FindFunction(G, FunctionName);
	if (!F) return TEXT("FAIL function node not found");
	G->Modify(); F->Modify();
	F->SetEnabledState(bEnabled ? ENodeEnabledState::Enabled : ENodeEnabledState::Disabled, true);
	G->NotifyGraphChanged(); System->MarkPackageDirty();
	return TEXT("ok");
}

FString UOTNiagaraLibrary::SetRendererMaterial(UNiagaraSystem* System, const FString& EmitterSub, UMaterialInterface* Material)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	FVersionedNiagaraEmitterData* D = H ? H->GetEmitterData() : nullptr;
	if (!D) return TEXT("FAIL no emitter");
	int32 N = 0;
	for (UNiagaraRendererProperties* RP : D->GetRenderers())
	{
		if (UNiagaraSpriteRendererProperties* S = Cast<UNiagaraSpriteRendererProperties>(RP)) { S->Modify(); S->Material = Material; ++N; }
		else if (UNiagaraRibbonRendererProperties* Rb = Cast<UNiagaraRibbonRendererProperties>(RP)) { Rb->Modify(); Rb->Material = Material; ++N; }
	}
	System->MarkPackageDirty();
	return FString::Printf(TEXT("ok %d renderers"), N);
}

static FString OTEnumOptions(UEnum* En)
{
	FString O; if (!En) return O;
	for (int32 i = 0; i < En->NumEnums() - 1; ++i) O += FString::Printf(TEXT("%s|%s; "), *En->GetNameStringByIndex(i), *En->GetDisplayNameTextByIndex(i).ToString());
	return O;
}

FString UOTNiagaraLibrary::DescribeModuleSwitches(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	UNiagaraGraph* G = H ? OTNiag::EmitterGraph(*H) : nullptr;
	UNiagaraNodeFunctionCall* F = OTNiag::FindFunction(G, FunctionName);
	if (!F) return TEXT("FAIL function node not found");
	FString R;
	for (UEdGraphPin* P : F->Pins)
	{
		if (P->Direction != EGPD_Input || OTNiag::IsParamMapPin(P)) continue;
		FNiagaraTypeDefinition T = UEdGraphSchema_Niagara::PinToTypeDefinition(P);
		R += FString::Printf(TEXT("PIN '%s' type=%s value='%s' opts=%s\n"), *P->PinName.ToString(), *T.GetName(), *P->DefaultValue, *OTEnumOptions(T.GetEnum()));
	}
	return R;
}

FString UOTNiagaraLibrary::SetModuleStaticSwitch(UNiagaraSystem* System, const FString& EmitterSub, const FString& FunctionName, const FString& PinName, const FString& Value)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	UNiagaraGraph* G = H ? OTNiag::EmitterGraph(*H) : nullptr;
	UNiagaraNodeFunctionCall* F = OTNiag::FindFunction(G, FunctionName);
	if (!F) return TEXT("FAIL function node not found");
	for (UEdGraphPin* P : F->Pins)
	{
		if (P->Direction != EGPD_Input || OTNiag::IsParamMapPin(P) || P->PinName.ToString() != PinName) continue;
		FNiagaraTypeDefinition T = UEdGraphSchema_Niagara::PinToTypeDefinition(P);
		FString V = Value;
		if (UEnum* En = T.GetEnum())
		{
			V.Empty();
			for (int32 i = 0; i < En->NumEnums() - 1; ++i)
				if (En->GetNameStringByIndex(i) == Value || En->GetDisplayNameTextByIndex(i).ToString() == Value) { V = En->GetNameStringByIndex(i); break; }
			if (V.IsEmpty()) return FString::Printf(TEXT("FAIL no enum value '%s'; opts=%s"), *Value, *OTEnumOptions(En));
		}
		G->Modify(); F->Modify(); P->Modify();
		P->DefaultValue = V; F->PinDefaultValueChanged(P);
		G->NotifyGraphChanged(); System->MarkPackageDirty();
		return FString::Printf(TEXT("ok %s = %s"), *PinName, *V);
	}
	return TEXT("FAIL pin not found");
}


FString UOTNiagaraLibrary::SetNiagaraTrackParameter(UObject* Track, const FString& Name, const FString& Type)
{
	UMovieSceneNiagaraParameterTrack* T = Cast<UMovieSceneNiagaraParameterTrack>(Track);
	if (!T) return TEXT("FAIL not a Niagara parameter track");
	FNiagaraTypeDefinition Def = FNiagaraTypeDefinition::GetFloatDef();
	if (Type == TEXT("vec2")) Def = FNiagaraTypeDefinition::GetVec2Def();
	else if (Type == TEXT("vec3")) Def = FNiagaraTypeDefinition::GetVec3Def();
	else if (Type == TEXT("vec4")) Def = FNiagaraTypeDefinition::GetVec4Def();
	else if (Type == TEXT("color")) Def = FNiagaraTypeDefinition::GetColorDef();
	T->Modify();
	T->SetParameter(FNiagaraVariable(Def, FName(*Name)));
	if (UMovieSceneNiagaraVectorParameterTrack* V = Cast<UMovieSceneNiagaraVectorParameterTrack>(T))   // v0.6: sections assert unless 2-4 channels
		V->SetChannelsUsed(Type == TEXT("vec2") ? 2 : (Type == TEXT("vec4") ? 4 : 3));
	return FString::Printf(TEXT("ok %s"), *T->GetParameter().GetName().ToString());
}


static FString OTSetPropText(UObject* O, const FString& Property, const FString& Value)
{
	FProperty* P = O->GetClass()->FindPropertyByName(FName(*Property));
	if (!P) return FString::Printf(TEXT("FAIL no property %s on %s"), *Property, *O->GetClass()->GetName());
	O->Modify(); O->PreEditChange(P);
	const TCHAR* R = P->ImportText_InContainer(*Value, O, O, PPF_None);
	FPropertyChangedEvent Ev(P); O->PostEditChangeProperty(Ev);
	FString Now; P->ExportText_InContainer(0, Now, O, O, O, PPF_None);
	return FString::Printf(TEXT("%s %s=%s"), R ? TEXT("ok") : TEXT("FAIL import"), *Property, *Now.Left(300));
}

FString UOTNiagaraLibrary::AddMeshRenderer(UNiagaraSystem* System, const FString& EmitterSub, UStaticMesh* Mesh, UMaterialInterface* Material, bool bDisableOtherRenderers)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	FVersionedNiagaraEmitterData* D = H ? H->GetEmitterData() : nullptr;
	if (!D || !Mesh) return TEXT("FAIL no emitter or mesh");
	FVersionedNiagaraEmitter VE = H->GetInstance();
	FString Out;
	if (bDisableOtherRenderers)
		for (UNiagaraRendererProperties* RP : D->GetRenderers()) { RP->Modify(); RP->SetIsEnabled(false); Out += TEXT("off ") + RP->GetClass()->GetName() + TEXT("; "); }
	UNiagaraMeshRendererProperties* MR = NewObject<UNiagaraMeshRendererProperties>(VE.Emitter, NAME_None, RF_Transactional);
	VE.Emitter->Modify();
	VE.Emitter->AddRenderer(MR, VE.Version);
	Out += OTSetPropText(MR, TEXT("Meshes"), FString::Printf(TEXT("((Mesh=\"%s\"))"), *Mesh->GetPathName())) + TEXT("; ");
	if (Material)
	{
		Out += OTSetPropText(MR, TEXT("bOverrideMaterials"), TEXT("True")) + TEXT("; ");
		Out += OTSetPropText(MR, TEXT("OverrideMaterials"), FString::Printf(TEXT("((ExplicitMat=\"%s\"))"), *Material->GetPathName())) + TEXT("; ");
	}
	MR->OnMeshChanged();
	System->MarkPackageDirty();
	return Out;
}

FString UOTNiagaraLibrary::SetRendererPropertyText(UNiagaraSystem* System, const FString& EmitterSub, const FString& ClassSub, const FString& Property, const FString& Value)
{
	const FNiagaraEmitterHandle* H = OTNiag::FindHandle(System, EmitterSub);
	FVersionedNiagaraEmitterData* D = H ? H->GetEmitterData() : nullptr;
	if (!D) return TEXT("FAIL no emitter");
	FString Out; int32 N = 0;
	for (UNiagaraRendererProperties* RP : D->GetRenderers())
		if (RP->GetClass()->GetName().Contains(ClassSub)) { Out += OTSetPropText(RP, Property, Value) + TEXT("; "); ++N; }
	System->MarkPackageDirty();
	return N ? Out : TEXT("FAIL no renderer matches");
}
