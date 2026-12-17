// Copyright (c) 2026 DPD Studio. MIT License, see LICENSE.
#include "OTKitLibrary.h"
#include "Landscape.h"
#include "LandscapeInfo.h"
#include "LandscapeProxy.h"
#include "LandscapeHeightfieldCollisionComponent.h"
#include "Editor.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Modules/ModuleManager.h"

ALandscape* UOTKitLibrary::CreateLandscapeFromPNG16(const FString& PngPath, FVector CentreLocation, FVector Scale, FString& OutMessage, int32 QuadsPerSection, int32 SectionsPerComponent)
{
	UWorld* World = GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
	if (!World) { OutMessage = TEXT("no editor world"); return nullptr; }
	TArray<uint8> File; if (!FFileHelper::LoadFileToArray(File, *PngPath)) { OutMessage = TEXT("cannot read png"); return nullptr; }
	IImageWrapperModule& IWM = FModuleManager::LoadModuleChecked<IImageWrapperModule>(FName("ImageWrapper"));
	TSharedPtr<IImageWrapper> W = IWM.CreateImageWrapper(EImageFormat::PNG);
	if (!W.IsValid() || !W->SetCompressed(File.GetData(), File.Num())) { OutMessage = TEXT("png decode failed"); return nullptr; }
	const int32 SX = W->GetWidth(), SY = W->GetHeight();
	TArray64<uint8> Raw; if (!W->GetRaw(ERGBFormat::Gray, 16, Raw)) { OutMessage = TEXT("png is not 16-bit gray"); return nullptr; }
	const int32 QPC = QuadsPerSection * SectionsPerComponent;
	if ((SX - 1) % QPC != 0 || (SY - 1) % QPC != 0) { OutMessage = FString::Printf(TEXT("size %dx%d not k*%d+1"), SX, SY, QPC); return nullptr; }
	TArray<uint16> H; H.SetNumUninitialized(SX * SY); FMemory::Memcpy(H.GetData(), Raw.GetData(), H.Num() * sizeof(uint16));
	TMap<FGuid, TArray<uint16>> HeightPerLayer; HeightPerLayer.Add(FGuid(), MoveTemp(H));
	TMap<FGuid, TArray<FLandscapeImportLayerInfo>> MatLayers; MatLayers.Add(FGuid(), TArray<FLandscapeImportLayerInfo>());
	const FVector Corner = CentreLocation - FVector((SX - 1) * Scale.X * 0.5, (SY - 1) * Scale.Y * 0.5, 0.0);
	ALandscape* L = World->SpawnActor<ALandscape>(Corner, FRotator::ZeroRotator);
	if (!L) { OutMessage = TEXT("spawn failed"); return nullptr; }
	L->SetActorRelativeScale3D(Scale);
	L->Import(FGuid::NewGuid(), 0, 0, SX - 1, SY - 1, SectionsPerComponent, QuadsPerSection, HeightPerLayer, *PngPath, MatLayers, ELandscapeImportAlphamapType::Additive, TArrayView<const FLandscapeLayer>());
	if (ULandscapeInfo* Info = L->GetLandscapeInfo()) { Info->UpdateLayerInfoMap(L); }
	L->SetActorLabel(TEXT("OT_Landscape"));
	OutMessage = FString::Printf(TEXT("ok %dx%d corner %s"), SX, SY, *Corner.ToString());
	return L;
}

bool UOTKitLibrary::GetLandscapeHeightAt(ALandscape* Landscape, float X, float Y, float& OutZ)
{
	if (!Landscape) return false;
	TOptional<float> Z = Landscape->GetHeightAtLocation(FVector(X, Y, 0.0), EHeightfieldSource::Editor);
	if (!Z.IsSet()) Z = Landscape->GetHeightAtLocation(FVector(X, Y, 0.0), EHeightfieldSource::Complex);
	if (!Z.IsSet()) return false;
	OutZ = Z.GetValue(); return true;
}
