import tiffile
import numpy as np

arr = tiffile.imread("/dls/k11/data/2024/mg38841-1/processing/1Cl_05CO3/Imaging/3_Labelled_data/43902.labels.cropped.tif")

print(type(arr))

print(arr.shape)
print(arr.dtype)
unique_vals, counts = np.unique(arr, return_counts = True)
value_counts = dict(zip(unique_vals, counts))


for val, cnt in value_counts.items():
    print(f"Value {val}: {cnt} pixels")


first_layer = arr[0,:,:]
print(first_layer.shape)
np.set_printoptions(threshold=np.inf)
print(first_layer)
