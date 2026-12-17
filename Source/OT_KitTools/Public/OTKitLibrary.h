// Copyright (c) 2026 DPD Studio. MIT License, see LICENSE.
#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "OTKitLibrary.generated.h"
class ALandscape;
UCLASS()
class OT_KITTOOLS_API UOTKitLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:
	/** Create a Landscape (non-World-Partition level) from a 16-bit grayscale PNG. Size must be (k*QuadsPerSection*SectionsPerComponent)+1, e.g. 1009 or 2017 with 63. Location = landscape CENTRE. Height: z = Location.Z + (h-32768)/128 * Scale.Z. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Landscape")
	static ALandscape* CreateLandscapeFromPNG16(const FString& PngPath, FVector CentreLocation, FVector Scale, FString& OutMessage, int32 QuadsPerSection = 63, int32 SectionsPerComponent = 1);
	/** World-space ground height under (X,Y); returns false if outside. */
	UFUNCTION(BlueprintCallable, Category = "OpenTide|Landscape")
	static bool GetLandscapeHeightAt(ALandscape* Landscape, float X, float Y, float& OutZ);
};
