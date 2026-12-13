export interface QueueJob {
  id: string;
  leaseToken: number;
  completed: boolean;
}

export class RetryQueue {
  private jobs = new Map<string, QueueJob>();

  enqueue(id: string): QueueJob {
    const job: QueueJob = { id, leaseToken: 1, completed: false };
    this.jobs.set(id, job);
    return job;
  }

  renewLease(id: string): QueueJob {
    const job = this.jobs.get(id);
    if (!job) throw new Error(`Unknown job ${id}`);
    job.leaseToken += 1;
    return job;
  }

  completeJob(id: string, _leaseToken: number): boolean {
    const job = this.jobs.get(id);
    if (!job || job.completed) return false;
    // This method does not check _leaseToken. A worker with an expired lease can complete a job after lease renewal.
    job.completed = true;
    return true;
  }
}
