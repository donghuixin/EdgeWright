"""Find the rigid transform that puts a new board revision where the old one sits in the enclosure model.

usage: python align_by_refdes.py pairs.json
pairs.json: {"CARD1": [[x,y,z] in new STEP, [x,y,z] in enclosure model], "U15": [...], ...}
Use >= 3 parts that did NOT move between revisions (check the residuals: a part with a large
residual has moved, drop it and run again). Prints the 4x4 matrix and the per-part residual (mm).
"""
import sys, json
import numpy as np


def kabsch(P, Q):
    cp, cq = P.mean(0), Q.mean(0)
    H = (P - cp).T @ (Q - cq)
    U, S, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    R = Vt.T @ np.diag([1, 1, d]) @ U.T
    return R, cq - R @ cp


def main(path):
    pairs = json.load(open(path))
    names = list(pairs)
    P = np.array([pairs[k][0] for k in names], float); Q = np.array([pairs[k][1] for k in names], float)
    R, t = kabsch(P, Q)
    M = np.eye(4); M[:3, :3] = R; M[:3, 3] = t
    np.set_printoptions(precision=4, suppress=True)
    print('matrix (new -> enclosure):'); print(M)
    for k, p, q in zip(names, P, Q):
        print('%-8s residual %.3f mm' % (k, np.linalg.norm(R @ p + t - q)))


if __name__ == '__main__':
    main(sys.argv[1])
